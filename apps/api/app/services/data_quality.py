"""Read-only integrity and quality audit for Nexora's local historical tick archive.

The audit never downloads, repairs, deletes, or rewrites archive data. It streams
Parquet in bounded batches and verifies the SQLite manifests against files.
"""
from __future__ import annotations

import math
import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from ..core import config
from ..domain.instruments import get_instrument
from .tick_archive import NORMALIZER_VERSION, sha256_file
from .tick_bars import AGGREGATION_VERSION, MAX_RANGE_DAYS, TIMEFRAME_MS

DEFAULT_TIMEFRAMES = tuple(TIMEFRAME_MS)
MAX_AUDIT_DAYS = MAX_RANGE_DAYS


@contextmanager
def _read_only_db_session():
    """Open the existing Nexora SQLite database without creating or mutating it."""
    database_path = Path(config.DB_PATH).resolve()
    if not database_path.is_file():
        raise RuntimeError(f"Nexora database does not exist yet: {database_path}")
    try:
        connection = sqlite3.connect(database_path.as_uri() + "?mode=ro", uri=True, timeout=30)
    except sqlite3.Error as exc:
        raise RuntimeError("Could not open the existing Nexora database in read-only mode.") from exc
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        yield connection
    except sqlite3.Error as exc:
        raise RuntimeError("Could not read the existing Nexora database in read-only mode.") from exc
    finally:
        connection.close()
TICK_COLUMNS = {
    "provider_id", "symbol", "normalizer_version", "session_date", "event_ts_ms",
    "bid", "ask", "ask_volume_millions", "bid_volume_millions", "record_index",
    "validation_status",
}
BAR_COLUMNS = {
    "provider_id", "symbol", "timeframe", "session_date", "aggregation_version",
    "normalizer_version", "bucket_start_ts_ms", "bucket_end_ts_ms",
    "first_event_ts_ms", "last_event_ts_ms", "tick_count", "spread_mean",
    *(f"{side}_{field}" for side in ("bid", "ask", "mid", "spread")
      for field in ("open", "high", "low", "close")),
}


def _normalise_symbols(symbols: list[str]) -> list[str]:
    selected = list(dict.fromkeys(str(item).upper().replace("/", "").strip() for item in symbols))
    if not selected or len(selected) > 7:
        raise ValueError("Select between one and seven unique active Forex pairs")
    invalid = [item for item in selected if not get_instrument(item)]
    if invalid:
        raise ValueError("Unsupported Forex pair(s): " + ", ".join(invalid))
    return selected


def _normalise_timeframes(timeframes: list[str] | tuple[str, ...]) -> list[str]:
    selected = list(dict.fromkeys(str(item).strip() for item in timeframes))
    if not selected:
        raise ValueError("Select at least one timeframe")
    invalid = [item for item in selected if item not in TIMEFRAME_MS]
    if invalid:
        raise ValueError("Unsupported timeframe(s): " + ", ".join(invalid))
    return selected


def _safe_data_path(value: str | Path | None) -> Path | None:
    if not value:
        return None
    root = Path(config.DATA_DIR).resolve()
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        return None
    return resolved


def _day_start_ms(day: date) -> int:
    return int(datetime.combine(day, time.min, tzinfo=timezone.utc).timestamp() * 1000)


def _missing_day_kind(day: date) -> str:
    return "EXPECTED_WEEKEND" if day.weekday() >= 5 else "MISSING_MANIFEST"


def _error(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message[:500]}


def _valid_sha256(value: Any) -> bool:
    text = str(value or "")
    return len(text) == 64 and all(character in "0123456789abcdefABCDEF" for character in text)


def _inspect_tick_parquet(path: Path, *, provider_id: str, symbol: str, day: date,
                          expected_ticks: int, expected_valid: int, expected_invalid: int,
                          expected_first_ts: int | None, expected_last_ts: int | None) -> dict[str, Any]:
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Historical archive quality inspection requires pyarrow. Install requirements.txt.") from exc

    parquet = pq.ParquetFile(path)
    missing = sorted(TICK_COLUMNS.difference(parquet.schema_arrow.names))
    if missing:
        raise ValueError("Normalized tick Parquet is missing columns: " + ", ".join(missing))
    if expected_ticks <= 0:
        raise ValueError("A COMPLETE tick manifest must contain at least one tick")
    if parquet.metadata.num_rows != expected_ticks:
        raise ValueError(
            f"Tick Parquet row count {parquet.metadata.num_rows} does not match manifest {expected_ticks}"
        )

    counts: Counter[str] = Counter()
    first_ts: int | None = None
    last_ts: int | None = None
    previous_valid_ts: int | None = None
    expected_record_index = 0
    max_valid_gap_ms = 0
    spread_min: float | None = None
    spread_max: float | None = None
    spread_sum = 0.0
    spread_count = 0
    invalid_examples: list[dict[str, Any]] = []
    day_start = _day_start_ms(day)
    day_end = day_start + 86_400_000

    columns = sorted(TICK_COLUMNS)
    for batch in parquet.iter_batches(batch_size=50_000, columns=columns):
        for row in batch.to_pylist():
            status = str(row.get("validation_status") or "").upper()
            counts[status] += 1
            record_index = int(row.get("record_index", -1))
            if record_index != expected_record_index:
                raise ValueError("Normalized tick record_index is not contiguous and source-ordered")
            expected_record_index += 1
            if row.get("provider_id") != provider_id or row.get("symbol") != symbol:
                raise ValueError("Tick Parquet contains a provider or symbol mismatch")
            if row.get("session_date") != day.isoformat():
                raise ValueError("Tick Parquet contains a session-date mismatch")
            if row.get("normalizer_version") != NORMALIZER_VERSION:
                raise ValueError("Tick Parquet normalizer version does not match the running application")
            ts = int(row["event_ts_ms"])
            first_ts = ts if first_ts is None else min(first_ts, ts)
            last_ts = ts if last_ts is None else max(last_ts, ts)
            # Invalid out-of-day source records are intentionally retained by
            # the BI5 normalizer with INVALID_TIMESTAMP for audit. Only a row
            # labelled VALID must be inside this UTC session day.
            if status == "VALID":
                if ts < day_start or ts >= day_end:
                    raise ValueError("A VALID tick timestamp falls outside its UTC session day")
                bid, ask = float(row["bid"]), float(row["ask"])
                ask_volume = float(row["ask_volume_millions"])
                bid_volume = float(row["bid_volume_millions"])
                if not all(math.isfinite(value) for value in (bid, ask, ask_volume, bid_volume)):
                    raise ValueError("A VALID tick contains a non-finite quote or volume")
                if bid <= 0 or ask < bid or ask_volume < 0 or bid_volume < 0:
                    raise ValueError("A VALID tick violates positive bid/ask or non-negative volume rules")
                spread = ask - bid
                spread_min = spread if spread_min is None else min(spread_min, spread)
                spread_max = spread if spread_max is None else max(spread_max, spread)
                spread_sum += spread
                spread_count += 1
                if previous_valid_ts is not None:
                    if ts < previous_valid_ts:
                        raise ValueError("VALID quote timestamps move backwards in the normalized source")
                    max_valid_gap_ms = max(max_valid_gap_ms, ts - previous_valid_ts)
                previous_valid_ts = ts
            elif status not in {
                "OUT_OF_ORDER", "DUPLICATE_RECORD", "INVALID_TIMESTAMP", "INVALID_PRICE",
                "INVALID_CROSSED_QUOTE", "INVALID_VOLUME",
            }:
                if len(invalid_examples) < 5:
                    invalid_examples.append({"record_index": row.get("record_index"), "status": status or "MISSING_STATUS"})

    actual_ticks = sum(counts.values())
    actual_valid = counts.get("VALID", 0)
    actual_invalid = actual_ticks - actual_valid
    if actual_ticks != expected_ticks:
        raise ValueError(f"Parquet status counts {actual_ticks} do not match expected tick count {expected_ticks}")
    if actual_valid != expected_valid or actual_invalid != expected_invalid:
        raise ValueError(
            "Parquet VALID/invalid counts do not match the SQLite daily manifest "
            f"(actual {actual_valid}/{actual_invalid}, expected {expected_valid}/{expected_invalid})"
        )
    if first_ts != expected_first_ts or last_ts != expected_last_ts:
        raise ValueError("Parquet first/last event timestamps do not match the SQLite daily manifest")
    if invalid_examples:
        raise ValueError("Parquet contains unrecognised validation statuses")

    return {
        "tick_count": actual_ticks,
        "valid_tick_count": actual_valid,
        "invalid_tick_count": actual_invalid,
        "invalid_rate_pct": round(actual_invalid / actual_ticks * 100.0, 6) if actual_ticks else 0.0,
        "validation_status_counts": dict(sorted(counts.items())),
        "first_event_ts_ms": first_ts,
        "last_event_ts_ms": last_ts,
        "maximum_valid_quote_gap_seconds": round(max_valid_gap_ms / 1000.0, 3),
        "spread": {
            "minimum": spread_min,
            "mean": round(spread_sum / spread_count, 10) if spread_count else None,
            "maximum": spread_max,
            "valid_quotes": spread_count,
        },
    }


def _inspect_bar_parquet(path: Path, *, provider_id: str, symbol: str, timeframe: str,
                         day: date, manifest: dict[str, Any], source_tick_sha256: str | None,
                         expected_valid_ticks: int) -> dict[str, Any]:
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Historical archive quality inspection requires pyarrow. Install requirements.txt.") from exc

    parquet = pq.ParquetFile(path)
    missing = sorted(BAR_COLUMNS.difference(parquet.schema_arrow.names))
    if missing:
        raise ValueError("Tick-bar Parquet is missing columns: " + ", ".join(missing))
    expected_bars = int(manifest.get("bar_count") or 0)
    if expected_bars <= 0:
        raise ValueError("A COMPLETE tick-bar manifest must contain at least one bar")
    if not _valid_sha256(manifest.get("parquet_sha256")):
        raise ValueError("Tick-bar manifest has no valid SHA-256 Parquet checksum")
    if not _valid_sha256(manifest.get("source_parquet_sha256")):
        raise ValueError("Tick-bar manifest has no valid source tick Parquet SHA-256")
    if manifest.get("aggregation_version") != AGGREGATION_VERSION:
        raise ValueError("Tick-bar manifest aggregation version does not match the running application")
    if parquet.metadata.num_rows != expected_bars:
        raise ValueError(f"Tick-bar Parquet row count does not match manifest ({parquet.metadata.num_rows}/{expected_bars})")
    if source_tick_sha256 and manifest.get("source_parquet_sha256") != source_tick_sha256:
        raise ValueError("Tick-bar manifest points to a different normalized tick source checksum")

    interval = TIMEFRAME_MS[timeframe]
    day_start = _day_start_ms(day)
    previous_bucket: int | None = None
    first_bucket: int | None = None
    last_bucket: int | None = None
    total_ticks = 0
    count = 0
    columns = sorted(BAR_COLUMNS)
    for batch in parquet.iter_batches(batch_size=10_000, columns=columns):
        for row in batch.to_pylist():
            if row.get("provider_id") != provider_id or row.get("symbol") != symbol:
                raise ValueError("Tick-bar Parquet contains a provider or symbol mismatch")
            if row.get("timeframe") != timeframe or row.get("session_date") != day.isoformat():
                raise ValueError("Tick-bar Parquet contains a timeframe or session-date mismatch")
            if row.get("aggregation_version") != AGGREGATION_VERSION:
                raise ValueError("Tick-bar Parquet aggregation version does not match the running application")
            if row.get("normalizer_version") != NORMALIZER_VERSION:
                raise ValueError("Tick-bar Parquet normalizer version does not match the running application")

            bucket = int(row["bucket_start_ts_ms"])
            bucket_end = int(row["bucket_end_ts_ms"])
            first_event, last_event = int(row["first_event_ts_ms"]), int(row["last_event_ts_ms"])
            if bucket % interval != 0 or bucket < day_start or bucket_end != bucket + interval:
                raise ValueError("Tick-bar bucket is not correctly UTC-aligned for its timeframe")
            if bucket_end > day_start + 86_400_000:
                raise ValueError("Tick-bar bucket crosses its UTC session-day boundary")
            if not bucket <= first_event <= last_event < bucket_end:
                raise ValueError("Tick-bar first/last event timestamps fall outside their bucket")
            if previous_bucket is not None and bucket <= previous_bucket:
                raise ValueError("Tick-bar buckets are not strictly increasing")
            previous_bucket = bucket
            first_bucket = bucket if first_bucket is None else first_bucket
            last_bucket = bucket

            ticks = int(row["tick_count"])
            if ticks < 1:
                raise ValueError("Tick-bar tick_count must be positive")
            total_ticks += ticks
            for side in ("bid", "ask", "mid", "spread"):
                values = [float(row[f"{side}_{field}"]) for field in ("open", "high", "low", "close")]
                if not all(math.isfinite(value) for value in values):
                    raise ValueError(f"Tick-bar {side} OHLC contains a non-finite value")
                open_value, high_value, low_value, close_value = values
                if high_value < max(open_value, low_value, close_value) or low_value > min(open_value, high_value, close_value):
                    raise ValueError(f"Tick-bar {side} OHLC values are internally inconsistent")
                if side == "spread":
                    if min(values) < 0:
                        raise ValueError("Tick-bar spread OHLC cannot be negative")
                elif min(values) <= 0:
                    raise ValueError(f"Tick-bar {side} OHLC must be positive")
            for field in ("open", "high", "low", "close"):
                bid_value = float(row[f"bid_{field}"])
                ask_value = float(row[f"ask_{field}"])
                if bid_value > ask_value:
                    raise ValueError(f"Tick-bar {field} quote is crossed")
            for field in ("open", "close"):
                expected_mid = (float(row[f"bid_{field}"]) + float(row[f"ask_{field}"])) / 2.0
                expected_spread = float(row[f"ask_{field}"]) - float(row[f"bid_{field}"])
                if not math.isclose(float(row[f"mid_{field}"]), expected_mid, rel_tol=1e-10, abs_tol=1e-12):
                    raise ValueError(f"Tick-bar {field} mid does not match its bid/ask quote")
                if not math.isclose(float(row[f"spread_{field}"]), expected_spread, rel_tol=1e-8, abs_tol=1e-12):
                    raise ValueError(f"Tick-bar {field} spread does not match its bid/ask quote")
            spread_mean = float(row["spread_mean"])
            if (not math.isfinite(spread_mean) or spread_mean < 0
                    or spread_mean < float(row["spread_low"]) - 1e-12
                    or spread_mean > float(row["spread_high"]) + 1e-12):
                raise ValueError("Tick-bar mean spread is invalid or outside the spread OHLC range")
            count += 1

    if count != expected_bars:
        raise ValueError("Tick-bar iteration row count does not match its Parquet metadata")
    if total_ticks != int(manifest.get("tick_count") or 0):
        raise ValueError(f"Tick-bar tick total does not match manifest ({total_ticks}/{manifest.get('tick_count')})")
    if total_ticks != int(expected_valid_ticks):
        raise ValueError(f"Tick-bar tick total does not match source VALID tick count ({total_ticks}/{expected_valid_ticks})")
    if first_bucket != manifest.get("first_bucket_ts_ms") or last_bucket != manifest.get("last_bucket_ts_ms"):
        raise ValueError("Tick-bar first/last bucket timestamps do not match the SQLite manifest")

    return {
        "bar_count": count,
        "tick_count": total_ticks,
        "first_bucket_ts_ms": first_bucket,
        "last_bucket_ts_ms": last_bucket,
    }


def audit_historical_tick_archive(
    *, symbols: list[str], start_date: date, end_date: date,
    timeframes: list[str] | tuple[str, ...] = DEFAULT_TIMEFRAMES,
    provider_id: str = "dukascopy_s3", verify_checksums: bool = True,
) -> dict[str, Any]:
    """Audit local raw/normalized tick and derived-bar manifests without writes/network."""
    selected_symbols = _normalise_symbols(symbols)
    selected_timeframes = _normalise_timeframes(timeframes)
    provider_id = str(provider_id).strip()
    if not provider_id or len(provider_id) > 80:
        raise ValueError("provider_id must contain 1 to 80 characters")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    day_count = (end_date - start_date).days + 1
    if day_count > MAX_AUDIT_DAYS:
        raise ValueError(f"A single quality audit is limited to {MAX_AUDIT_DAYS} calendar days")

    with _read_only_db_session() as conn:
        tick_rows = conn.execute(
            """SELECT * FROM historical_tick_days WHERE provider_id=? AND symbol IN ({})
               AND session_date>=? AND session_date<=? ORDER BY symbol,session_date""".format(
                ",".join("?" for _ in selected_symbols)
            ),
            [provider_id, *selected_symbols, start_date.isoformat(), end_date.isoformat()],
        ).fetchall()
        bar_rows = conn.execute(
            """SELECT * FROM historical_tick_bar_days WHERE provider_id=? AND symbol IN ({})
               AND timeframe IN ({}) AND session_date>=? AND session_date<=?
               ORDER BY symbol,timeframe,session_date""".format(
                ",".join("?" for _ in selected_symbols),
                ",".join("?" for _ in selected_timeframes),
            ),
            [provider_id, *selected_symbols, *selected_timeframes, start_date.isoformat(), end_date.isoformat()],
        ).fetchall()

    tick_lookup = {(row["symbol"], row["session_date"]): dict(row) for row in tick_rows}
    bar_lookup = {
        (row["symbol"], row["timeframe"], row["session_date"]): dict(row)
        for row in bar_rows
    }
    items: list[dict[str, Any]] = []
    summary = {
        "calendar_days": day_count,
        "weekday_dates": sum(1 for offset in range(day_count) if (start_date + timedelta(days=offset)).weekday() < 5),
        "tick_days": Counter(), "bar_days": Counter(),
        "tick_count": 0, "valid_tick_count": 0, "invalid_tick_count": 0,
        "bar_count": 0, "bar_tick_count": 0,
        "integrity_errors": 0, "warnings": 0,
        "complete_tick_manifests": 0, "complete_bar_manifests": 0,
    }

    for symbol in selected_symbols:
        for offset in range(day_count):
            day = start_date + timedelta(days=offset)
            key = (symbol, day.isoformat())
            tick_manifest = tick_lookup.get(key)
            item: dict[str, Any] = {
                "symbol": symbol, "session_date": day.isoformat(),
                "tick_status": None, "tick_metrics": None, "bars": [],
                "warnings": [], "errors": [],
            }
            source_tick_sha256 = None
            if tick_manifest is None:
                state = _missing_day_kind(day)
                item["tick_status"] = state
                summary["tick_days"][state] += 1
                if state == "MISSING_MANIFEST":
                    item["warnings"].append(_error("MISSING_TICK_MANIFEST", "No daily tick manifest exists for this weekday."))
            else:
                state = str(tick_manifest.get("status") or "UNKNOWN").upper()
                item["tick_status"] = state
                summary["tick_days"][state] += 1
                if state in {"NO_DATA", "NO_TICKS"}:
                    item["warnings"].append(_error(state, f"Provider archive status is {state}; no quote bars can be built for this day."))
                elif state == "FAILED":
                    item["errors"].append(_error("TICK_DAY_FAILED", str(tick_manifest.get("error") or "Tick ingestion failed.")))
                elif state == "COMPLETE":
                    summary["complete_tick_manifests"] += 1
                    summary["tick_count"] += int(tick_manifest.get("tick_count") or 0)
                    summary["valid_tick_count"] += int(tick_manifest.get("valid_tick_count") or 0)
                    summary["invalid_tick_count"] += int(tick_manifest.get("invalid_tick_count") or 0)
                    raw_path = _safe_data_path(tick_manifest.get("raw_path"))
                    parquet_path = _safe_data_path(tick_manifest.get("parquet_path"))
                    source_tick_sha256 = str(tick_manifest.get("parquet_sha256") or "") or None
                    if raw_path is None or not raw_path.is_file():
                        item["errors"].append(_error("RAW_FILE_MISSING", "Completed tick manifest points to a missing or unsafe raw BI5 file."))
                    if parquet_path is None or not parquet_path.is_file():
                        item["errors"].append(_error("TICK_PARQUET_MISSING", "Completed tick manifest points to a missing or unsafe normalized Parquet file."))
                    if raw_path and raw_path.is_file():
                        try:
                            expected_size = int(tick_manifest.get("raw_size_bytes") or 0)
                            actual_size = raw_path.stat().st_size
                            if expected_size <= 0 or actual_size != expected_size:
                                item["errors"].append(_error("RAW_SIZE_MISMATCH", f"Raw BI5 size mismatch ({actual_size}/{expected_size} bytes)."))
                            expected_hash = str(tick_manifest.get("raw_sha256") or "")
                            if not _valid_sha256(expected_hash) or (verify_checksums and sha256_file(raw_path) != expected_hash):
                                item["errors"].append(_error("RAW_CHECKSUM_MISMATCH", "Raw BI5 SHA-256 is missing, malformed or does not match its daily manifest."))
                        except OSError as exc:
                            item["errors"].append(_error("RAW_FILE_UNREADABLE", f"Cannot inspect raw BI5 file: {exc}"))
                    if parquet_path and parquet_path.is_file():
                        try:
                            if not _valid_sha256(source_tick_sha256):
                                raise ValueError("Normalized tick manifest has no valid Parquet SHA-256")
                            actual_tick_sha256 = sha256_file(parquet_path) if verify_checksums else source_tick_sha256
                            if verify_checksums and actual_tick_sha256 != source_tick_sha256:
                                raise ValueError("Normalized tick Parquet SHA-256 does not match its daily manifest")
                            metrics = _inspect_tick_parquet(
                                parquet_path, provider_id=provider_id, symbol=symbol, day=day,
                                expected_ticks=int(tick_manifest.get("tick_count") or 0),
                                expected_valid=int(tick_manifest.get("valid_tick_count") or 0),
                                expected_invalid=int(tick_manifest.get("invalid_tick_count") or 0),
                                expected_first_ts=tick_manifest.get("first_event_ts_ms"),
                                expected_last_ts=tick_manifest.get("last_event_ts_ms"),
                            )
                            item["tick_metrics"] = metrics
                            if metrics["invalid_tick_count"]:
                                item["warnings"].append(_error(
                                    "INVALID_SOURCE_TICKS_PRESENT",
                                    f"{metrics['invalid_tick_count']} source ticks ({metrics['invalid_rate_pct']}%) are retained but excluded from derived bars.",
                                ))
                        except Exception as exc:
                            item["errors"].append(_error("TICK_PARQUET_INVALID", f"{type(exc).__name__}: {exc}"))
                    if not item["errors"] and int(tick_manifest.get("valid_tick_count") or 0) <= 0:
                        item["warnings"].append(_error("NO_VALID_QUOTES", "The completed archive day contains no VALID quote ticks."))
                else:
                    item["errors"].append(_error("UNKNOWN_TICK_STATUS", f"Unknown daily tick status: {state}"))

            for timeframe in selected_timeframes:
                bar_key = (symbol, timeframe, day.isoformat())
                bar_manifest = bar_lookup.get(bar_key)
                bar_item: dict[str, Any] = {"timeframe": timeframe, "status": None, "metrics": None,
                                            "warnings": [], "errors": []}
                if tick_manifest is None or item["tick_status"] in {"NO_DATA", "NO_TICKS"}:
                    if bar_manifest is None:
                        bar_item["status"] = "NOT_EXPECTED"
                    else:
                        bar_item["status"] = "ORPHANED"
                        bar_item["errors"].append(_error(
                            "ORPHANED_BAR_MANIFEST",
                            "A derived-bar manifest exists without a COMPLETE source tick-day manifest.",
                        ))
                elif item["tick_status"] != "COMPLETE":
                    if bar_manifest is None:
                        bar_item["status"] = "NOT_AUDITABLE"
                    else:
                        bar_item["status"] = "ORPHANED"
                        bar_item["errors"].append(_error(
                            "ORPHANED_BAR_MANIFEST",
                            "A derived-bar manifest exists while its source tick-day manifest is not COMPLETE.",
                        ))
                elif bar_manifest is None:
                    bar_item["status"] = "MISSING_MANIFEST"
                    bar_item["warnings"].append(_error("MISSING_BAR_MANIFEST", "No derived-bar manifest exists for this timeframe/day."))
                else:
                    bar_state = str(bar_manifest.get("status") or "UNKNOWN").upper()
                    bar_item["status"] = bar_state
                    if bar_state == "FAILED":
                        bar_item["errors"].append(_error("BAR_DAY_FAILED", str(bar_manifest.get("error") or "Tick-bar build failed.")))
                    elif bar_state == "NO_VALID_TICKS":
                        if int(tick_manifest.get("valid_tick_count") or 0) > 0:
                            bar_item["errors"].append(_error(
                                "BAR_STATUS_MISMATCH",
                                "Tick-bar manifest says NO_VALID_TICKS, but the source tick manifest records valid quotes.",
                            ))
                        else:
                            bar_item["warnings"].append(_error("NO_VALID_TICKS", "No VALID ticks were available to aggregate."))
                    elif bar_state == "COMPLETE":
                        summary["complete_bar_manifests"] += 1
                        bar_path = _safe_data_path(bar_manifest.get("parquet_path"))
                        if bar_path is None or not bar_path.is_file():
                            bar_item["errors"].append(_error("BAR_PARQUET_MISSING", "Completed bar manifest points to a missing or unsafe Parquet file."))
                        else:
                            try:
                                expected_bar_hash = str(bar_manifest.get("parquet_sha256") or "")
                                if not _valid_sha256(expected_bar_hash):
                                    raise ValueError("Tick-bar manifest has no valid Parquet SHA-256")
                                bar_hash = sha256_file(bar_path) if verify_checksums else expected_bar_hash
                                if verify_checksums and bar_hash != expected_bar_hash:
                                    raise ValueError("Tick-bar Parquet SHA-256 does not match its manifest")
                                metrics = _inspect_bar_parquet(
                                    bar_path, provider_id=provider_id, symbol=symbol,
                                    timeframe=timeframe, day=day, manifest=bar_manifest,
                                    source_tick_sha256=source_tick_sha256,
                                    expected_valid_ticks=int(tick_manifest.get("valid_tick_count") or 0),
                                )
                                bar_item["metrics"] = metrics
                                summary["bar_count"] += metrics["bar_count"]
                                summary["bar_tick_count"] += metrics["tick_count"]
                            except Exception as exc:
                                bar_item["errors"].append(_error("BAR_PARQUET_INVALID", f"{type(exc).__name__}: {exc}"))
                    else:
                        bar_item["errors"].append(_error("UNKNOWN_BAR_STATUS", f"Unknown tick-bar status: {bar_state}"))
                item["bars"].append(bar_item)
                if bar_item["status"] != "NOT_EXPECTED":
                    summary["bar_days"][bar_item["status"]] += 1
                summary["integrity_errors"] += len(bar_item["errors"])
                summary["warnings"] += len(bar_item["warnings"])

            summary["integrity_errors"] += len(item["errors"])
            summary["warnings"] += len(item["warnings"])
            items.append(item)

    if summary["integrity_errors"]:
        overall_status = "BLOCKED"
    elif summary["complete_tick_manifests"] == 0:
        overall_status = "NO_ARCHIVE_DATA"
    elif summary["warnings"]:
        overall_status = "READY_WITH_WARNINGS"
    else:
        overall_status = "READY"

    return {
        "provider_id": provider_id,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "symbols": selected_symbols,
        "timeframes": selected_timeframes,
        "verify_checksums": bool(verify_checksums),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": overall_status,
        "summary": {**summary, "tick_days": dict(sorted(summary["tick_days"].items())),
                    "bar_days": dict(sorted(summary["bar_days"].items()))},
        "items": items,
        "safety": {
            "network_requests": 0,
            "archive_writes": 0,
            "database_writes": 0,
            "broker_execution_enabled": False,
        },
        "interpretation": [
            "EXPECTED_WEEKEND means the provider-day manifest is absent on Saturday or Sunday; it is not counted as a data failure.",
            "MISSING_MANIFEST on a weekday is a coverage warning, not proof that the provider had data for that date.",
            "NO_DATA and NO_TICKS are distinct from FAILED and are not silently treated as successful quote sessions.",
            "VALID quote ticks alone contribute to derived bars. Invalid source records remain preserved for audit.",
            "Tick totals and COMPLETE-day counters are read from SQLite manifests; Parquet row-level metrics are verified independently when file checks pass.",
            "READY is an integrity result for this selected provider/date/symbol/timeframe scope, not a claim of continuous market coverage or trading profitability.",
        ],
    }
