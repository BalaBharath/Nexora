"""Local OHLC data catalogue, diagnostics and deterministic timeframe aggregation.

The quality report deliberately uses a UTC weekday approximation. It does not
claim to know provider holidays, broker session windows or daylight-saving
market calendars. Resampling is conservative: only complete, UTC-aligned
intraday buckets are stored, and an existing target dataset is never mixed.
"""
from datetime import datetime, timedelta, timezone
from itertools import groupby
import math

from ..core.database import db_session
from ..domain.instruments import get_instrument, get_instruments, validate_timeframe
from .event_store import record_event, utc_now

TIMEFRAME_SECONDS = {
    "1m": 60,
    "5m": 5 * 60,
    "15m": 15 * 60,
    "1h": 60 * 60,
    "4h": 4 * 60 * 60,
    "1d": 24 * 60 * 60,
}


def _weekend_grid_points(anchor: datetime, total_steps: int, step_seconds: int) -> int:
    """Count expected grid points on Saturday/Sunday between two stored bars."""
    last_index = total_steps - 1
    if last_index <= 0:
        return 0

    end = anchor + timedelta(seconds=last_index * step_seconds)
    day = anchor.date()
    weekend_points = 0
    while day <= end.date():
        if day.weekday() >= 5:
            day_start = datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc)
            day_end = day_start + timedelta(days=1)
            first_index = max(
                1,
                math.ceil((day_start - anchor).total_seconds() / step_seconds),
            )
            last_day_index = min(
                last_index,
                int(((day_end - timedelta(microseconds=1)) - anchor).total_seconds() // step_seconds),
            )
            if last_day_index >= first_index:
                weekend_points += last_day_index - first_index + 1
        day += timedelta(days=1)
    return weekend_points


def get_data_catalogue() -> dict:
    """Return stored symbol/timeframe datasets with ranges and import metadata."""
    with db_session() as conn:
        rows = conn.execute(
            """SELECT symbol, timeframe, COUNT(*) AS bar_count,
                      MIN(timestamp) AS first_timestamp,
                      MAX(timestamp) AS last_timestamp,
                      COUNT(DISTINCT source) AS source_count
               FROM bars GROUP BY symbol, timeframe
               ORDER BY symbol, timeframe"""
        ).fetchall()
        imports = conn.execute(
            """SELECT symbol, timeframe, COUNT(*) AS import_count,
                      MAX(uploaded_at) AS latest_import_at
               FROM data_imports GROUP BY symbol, timeframe"""
        ).fetchall()
        total_imports = sum(row["import_count"] for row in imports if get_instrument(row["symbol"]))

    import_map = {(row["symbol"], row["timeframe"]): dict(row) for row in imports}
    items = []
    instrument_map = {item["symbol"]: item for item in get_instruments()}
    for row in rows:
        item = dict(row)
        instrument = instrument_map.get(item["symbol"], {})
        if not instrument:
            # Legacy rows for deferred asset classes remain stored but are not
            # surfaced as active Forex datasets.
            continue
        meta = import_map.get((item["symbol"], item["timeframe"]), {})
        item["instrument_name"] = instrument.get("name", item["symbol"])
        item["asset_class"] = instrument.get("asset_class", "UNKNOWN")
        item["import_count"] = meta.get("import_count", 0)
        item["latest_import_at"] = meta.get("latest_import_at")
        items.append(item)

    return {
        "items": items,
        "summary": {
            "available_datasets": len(items),
            "symbols_with_data": len({item["symbol"] for item in items}),
            "total_bars": sum(item["bar_count"] for item in items),
            "import_batches": total_imports,
        },
    }


def get_import_history(limit: int = 50) -> list[dict]:
    """Return recent immutable CSV import-batch metadata."""
    safe_limit = max(1, min(int(limit), 200))
    with db_session() as conn:
        rows = conn.execute(
            """SELECT import_id, uploaded_at, symbol, timeframe, source, sha256,
                      raw_archive_path, rows_received, rows_inserted,
                      first_timestamp, last_timestamp, validation_state
               FROM data_imports ORDER BY uploaded_at DESC LIMIT ?""",
            (safe_limit,),
        ).fetchall()
    return [dict(row) for row in rows if get_instrument(row["symbol"])]


def get_data_quality(symbol: str, timeframe: str, sample_limit: int = 20) -> dict:
    """Audit stored OHLC rows and report potential missing weekday intervals.

    Weekend intervals are excluded using a simple UTC weekday calendar. Public
    holidays, Sunday-open windows, broker sessions and DST are not modelled.
    The report is diagnostic and never edits or deletes stored bars.
    """
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown research symbol: {symbol}")
    validate_timeframe(timeframe)
    interval = TIMEFRAME_SECONDS[timeframe]
    safe_sample_limit = max(1, min(int(sample_limit), 100))

    with db_session() as conn:
        cursor = conn.execute(
            """SELECT timestamp, open, high, low, close, volume, source, quality
               FROM bars WHERE symbol=? AND timeframe=? ORDER BY timestamp""",
            (symbol, timeframe),
        )
        row_count = 0
        invalid_count = 0
        invalid_samples = []
        off_grid_transitions = 0
        missing_intervals = 0
        gaps = []
        first_timestamp = None
        last_timestamp = None
        previous_time = None

        for row in cursor:
            row_count += 1
            timestamp_text = row["timestamp"]
            if first_timestamp is None:
                first_timestamp = timestamp_text
            last_timestamp = timestamp_text

            values = [row["open"], row["high"], row["low"], row["close"], row["volume"]]
            valid_numbers = all(isinstance(value, (int, float)) and math.isfinite(value) for value in values)
            if not valid_numbers:
                invalid = True
            else:
                open_price, high, low, close, volume = values
                invalid = (
                    min(open_price, high, low, close) <= 0
                    or volume < 0
                    or high < max(open_price, close, low)
                    or low > min(open_price, close, high)
                )
            if invalid:
                invalid_count += 1
                if len(invalid_samples) < 10:
                    invalid_samples.append(timestamp_text)

            current_time = datetime.fromisoformat(timestamp_text.replace("Z", "+00:00"))
            if current_time.tzinfo is None:
                current_time = current_time.replace(tzinfo=timezone.utc)
            current_time = current_time.astimezone(timezone.utc)

            if previous_time is not None:
                delta_seconds = (current_time - previous_time).total_seconds()
                steps = 0
                if delta_seconds <= 0:
                    off_grid_transitions += 1
                else:
                    ratio = delta_seconds / interval
                    candidate_steps = round(ratio)
                    if candidate_steps < 1 or abs(ratio - candidate_steps) > 1e-9:
                        off_grid_transitions += 1
                    else:
                        steps = candidate_steps
                if steps:
                    weekend_steps = _weekend_grid_points(previous_time, steps, interval)
                    missing_here = max(0, steps - 1 - weekend_steps)
                    if missing_here:
                        missing_intervals += missing_here
                        if len(gaps) < safe_sample_limit:
                            gaps.append({
                                "from": previous_time.isoformat(),
                                "to": current_time.isoformat(),
                                "missing_intervals": missing_here,
                            })
            previous_time = current_time

    observed_transitions = max(0, row_count - 1)
    expected_transitions = observed_transitions + missing_intervals
    completeness = (
        round(observed_transitions / expected_transitions * 100, 2)
        if expected_transitions > 0 else (100.0 if row_count >= 2 else 0.0)
    )
    if row_count < 2:
        status = "INSUFFICIENT_DATA"
    elif invalid_count or off_grid_transitions:
        status = "NEEDS_REVIEW"
    elif missing_intervals:
        status = "POTENTIAL_GAPS"
    else:
        status = "GOOD"

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "quality_status": status,
        "bar_count": row_count,
        "first_timestamp": first_timestamp,
        "last_timestamp": last_timestamp,
        "missing_interval_count": missing_intervals,
        "gap_segment_count": len(gaps),
        "gaps": gaps,
        "off_grid_transition_count": off_grid_transitions,
        "invalid_ohlc_count": invalid_count,
        "invalid_samples": invalid_samples,
        "estimated_completeness_pct": completeness,
        "calendar_assumption": (
            "UTC weekdays only. Full Saturday/Sunday intervals are excluded; "
            "holidays, Sunday-open windows, broker sessions and daylight-saving "
            "calendars are not modelled. Gaps are diagnostic, not confirmed feed outages."
        ),
        "data_modified": False,
    }


def resample_bars(symbol: str, source_timeframe: str, target_timeframe: str) -> dict:
    """Persist complete UTC-aligned intraday bars derived from a lower timeframe."""
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown research symbol: {symbol}")
    validate_timeframe(source_timeframe)
    validate_timeframe(target_timeframe)

    source_seconds = TIMEFRAME_SECONDS[source_timeframe]
    target_seconds = TIMEFRAME_SECONDS[target_timeframe]
    if target_timeframe == "1d" or source_timeframe == "1d":
        raise ValueError("Daily resampling is disabled until an explicit provider/session calendar is configured")
    if target_seconds <= source_seconds or target_seconds % source_seconds != 0:
        raise ValueError("Target timeframe must be a larger exact multiple of the source timeframe")

    expected_rows = target_seconds // source_seconds
    derived_rows = []
    source_rows_read = 0
    incomplete_buckets = 0

    with db_session() as conn:
        existing_target = conn.execute(
            "SELECT COUNT(*) AS n FROM bars WHERE symbol=? AND timeframe=?",
            (symbol, target_timeframe),
        ).fetchone()["n"]
        if existing_target:
            raise ValueError(
                f"Target dataset {symbol}/{target_timeframe} already contains bars; "
                "resampling will not mix derived and imported data"
            )

        cursor = conn.execute(
            """SELECT timestamp, open, high, low, close, volume
               FROM bars WHERE symbol=? AND timeframe=? ORDER BY timestamp""",
            (symbol, source_timeframe),
        )

        def bucket_key(row):
            parsed = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return int(parsed.astimezone(timezone.utc).timestamp()) // target_seconds

        for bucket_index, grouped_rows in groupby(cursor, key=bucket_key):
            rows = list(grouped_rows)
            source_rows_read += len(rows)
            bucket_start_epoch = bucket_index * target_seconds
            bucket_start = datetime.fromtimestamp(bucket_start_epoch, tz=timezone.utc)
            complete = len(rows) == expected_rows

            if complete:
                for index, row in enumerate(rows):
                    parsed = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    expected_epoch = bucket_start_epoch + index * source_seconds
                    expected_time = datetime.fromtimestamp(expected_epoch, tz=timezone.utc)
                    if parsed.astimezone(timezone.utc) != expected_time:
                        complete = False
                        break

            if not complete:
                incomplete_buckets += 1
                continue

            derived_rows.append((
                symbol,
                target_timeframe,
                bucket_start.isoformat(),
                float(rows[0]["open"]),
                max(float(row["high"]) for row in rows),
                min(float(row["low"]) for row in rows),
                float(rows[-1]["close"]),
                sum(float(row["volume"]) for row in rows),
                f"resample:{source_timeframe}",
                "DERIVED",
            ))

        if not derived_rows:
            raise ValueError(
                "No complete UTC-aligned target buckets were found. "
                "Check source coverage and timestamps before resampling."
            )

        before = conn.total_changes
        conn.executemany(
            """INSERT OR IGNORE INTO bars
               (symbol,timeframe,timestamp,open,high,low,close,volume,source,quality)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            derived_rows,
        )
        inserted = conn.total_changes - before

    result = {
        "symbol": symbol,
        "source_timeframe": source_timeframe,
        "target_timeframe": target_timeframe,
        "source_rows_read": source_rows_read,
        "target_bars_created": inserted,
        "incomplete_buckets_skipped": incomplete_buckets,
        "first_timestamp": derived_rows[0][2],
        "last_timestamp": derived_rows[-1][2],
        "source": f"resample:{source_timeframe}",
        "quality": "DERIVED",
        "live_data_used": False,
    }
    record_event(
        "OBSERVATION",
        utc_now(),
        "data-resampler",
        {"action": "TIMEFRAME_RESAMPLE", **result},
        symbol=symbol,
    )
    return result
