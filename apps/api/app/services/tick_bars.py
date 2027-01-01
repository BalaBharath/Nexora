"""UTC tick-to-bar aggregation and local coverage manifests.

Only validated quotes are used. Invalid source ticks remain preserved in the
raw tick Parquet archive and are excluded from derived research bars.
"""
from __future__ import annotations

import math
import os
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from typing import Iterator

from ..core import config
from ..core.database import db_session
from ..domain.instruments import get_instruments, get_instrument
from .tick_archive import NORMALIZER_VERSION, get_tick_day, parquet_normalizer_version, sha256_file

AGGREGATION_VERSION = "nexora.tick-bars.v1"
TIMEFRAME_MS = {
    "1m": 60_000,
    "5m": 300_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
}
BATCH_ROWS = 50_000
MAX_RANGE_DAYS = 31
MAX_RESEARCH_RANGE_DAYS = 365


def tick_bar_path(provider_id: str, symbol: str, timeframe: str, session_date: date) -> Path:
    return (
        config.DATA_DIR / "tick_bars" / f"provider={provider_id}" / f"symbol={symbol}"
        / f"timeframe={timeframe}" / f"year={session_date.year:04d}"
        / f"month={session_date.month:02d}" / f"day={session_date.day:02d}"
        / "part-00000.parquet"
    )


def _safe_data_path(relative_or_absolute: str | Path) -> Path:
    root = config.DATA_DIR.resolve()
    candidate = Path(relative_or_absolute)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError("Archive path escaped the configured data directory")
    return resolved


def iter_valid_ticks(parquet_path: Path, session_date: date) -> Iterator[dict]:
    """Stream validated normalized ticks from one daily Parquet partition."""
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Tick research requires pyarrow. Install requirements.txt.") from exc

    parquet = pq.ParquetFile(Path(parquet_path))
    required = {
        "provider_id", "symbol", "normalizer_version", "session_date", "event_ts_ms",
        "bid", "ask", "ask_volume_millions", "bid_volume_millions", "validation_status",
    }
    missing = required.difference(parquet.schema_arrow.names)
    if missing:
        raise ValueError(f"Tick archive is missing required columns: {', '.join(sorted(missing))}")

    previous_event_ts = -1
    for batch in parquet.iter_batches(batch_size=BATCH_ROWS, columns=sorted(required)):
        rows = batch.to_pydict()
        for index, state in enumerate(rows["validation_status"]):
            if state != "VALID":
                continue
            version = rows["normalizer_version"][index]
            if version != NORMALIZER_VERSION:
                raise ValueError(
                    f"Tick archive uses {version!r}; rebuild normalized Parquet with "
                    "scripts/rebuild-forex-tick-archive.py before aggregating."
                )
            event_ts_ms = int(rows["event_ts_ms"][index])
            if event_ts_ms < previous_event_ts:
                raise ValueError(
                    "Validated tick timestamps are not monotonic. Rebuild the normalized archive "
                    "with the current normalizer before aggregating."
                )
            event_day = datetime.fromtimestamp(event_ts_ms / 1000, tz=timezone.utc).date()
            if event_day != session_date:
                raise ValueError("A daily tick partition contains an event outside its UTC session date")
            bid = float(rows["bid"][index])
            ask = float(rows["ask"][index])
            ask_volume = float(rows["ask_volume_millions"][index])
            bid_volume = float(rows["bid_volume_millions"][index])
            if (not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask < bid
                    or not math.isfinite(ask_volume) or not math.isfinite(bid_volume)
                    or ask_volume < 0 or bid_volume < 0):
                raise ValueError("A tick marked VALID contains invalid quote or volume fields")
            yield {
                "event_ts_ms": event_ts_ms,
                "bid": bid,
                "ask": ask,
                "ask_volume_millions": ask_volume,
                "bid_volume_millions": bid_volume,
            }
            previous_event_ts = event_ts_ms


def _new_bar(provider_id: str, symbol: str, timeframe: str, session_date: date,
             bucket_start: int, tick: dict) -> dict:
    bid, ask = tick["bid"], tick["ask"]
    mid, spread = (bid + ask) / 2.0, ask - bid
    bar = {
        "provider_id": provider_id,
        "symbol": symbol,
        "timeframe": timeframe,
        "session_date": session_date.isoformat(),
        "aggregation_version": AGGREGATION_VERSION,
        "normalizer_version": NORMALIZER_VERSION,
        "bucket_start_ts_ms": bucket_start,
        "bucket_end_ts_ms": bucket_start + TIMEFRAME_MS[timeframe],
        "first_event_ts_ms": tick["event_ts_ms"],
        "last_event_ts_ms": tick["event_ts_ms"],
        "tick_count": 1,
        "ask_quote_volume_millions_sum": tick["ask_volume_millions"],
        "bid_quote_volume_millions_sum": tick["bid_volume_millions"],
        "spread_mean": spread,
    }
    for name, value in (("bid", bid), ("ask", ask), ("mid", mid), ("spread", spread)):
        bar[f"{name}_open"] = value
        bar[f"{name}_high"] = value
        bar[f"{name}_low"] = value
        bar[f"{name}_close"] = value
    return bar


def _update_bar(bar: dict, tick: dict) -> None:
    bid, ask = tick["bid"], tick["ask"]
    values = {"bid": bid, "ask": ask, "mid": (bid + ask) / 2.0, "spread": ask - bid}
    old_count = bar["tick_count"]
    for name, value in values.items():
        bar[f"{name}_high"] = max(bar[f"{name}_high"], value)
        bar[f"{name}_low"] = min(bar[f"{name}_low"], value)
        bar[f"{name}_close"] = value
    bar["tick_count"] = old_count + 1
    bar["spread_mean"] += (values["spread"] - bar["spread_mean"]) / bar["tick_count"]
    bar["ask_quote_volume_millions_sum"] += tick["ask_volume_millions"]
    bar["bid_quote_volume_millions_sum"] += tick["bid_volume_millions"]
    bar["last_event_ts_ms"] = tick["event_ts_ms"]


def aggregate_tick_day(parquet_path: Path, provider_id: str, symbol: str,
                       timeframe: str, session_date: date) -> list[dict]:
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported tick timeframe: {timeframe}")
    interval = TIMEFRAME_MS[timeframe]
    output: list[dict] = []
    active = None
    for tick in iter_valid_ticks(parquet_path, session_date):
        bucket_start = (tick["event_ts_ms"] // interval) * interval
        if active is None:
            active = _new_bar(provider_id, symbol, timeframe, session_date, bucket_start, tick)
        elif bucket_start == active["bucket_start_ts_ms"]:
            _update_bar(active, tick)
        elif bucket_start > active["bucket_start_ts_ms"]:
            output.append(active)
            active = _new_bar(provider_id, symbol, timeframe, session_date, bucket_start, tick)
        else:
            raise ValueError("Tick stream moved backwards across an aggregation bucket")
    if active is not None:
        output.append(active)
    return output


def _write_bars_atomic(bars: list[dict], output_path: Path) -> str:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Tick bar storage requires pyarrow. Install requirements.txt.") from exc
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".part")
    temporary.unlink(missing_ok=True)
    try:
        table = pa.Table.from_pylist(bars)
        pq.write_table(table, temporary, compression="zstd", use_dictionary=[
            "provider_id", "symbol", "timeframe", "session_date", "aggregation_version", "normalizer_version",
        ])
        os.replace(temporary, output_path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return sha256_file(output_path)


def upsert_tick_bar_day(record: dict) -> None:
    fields = [
        "provider_id", "symbol", "timeframe", "session_date", "status",
        "source_parquet_sha256", "parquet_path", "parquet_sha256", "tick_count",
        "bar_count", "first_bucket_ts_ms", "last_bucket_ts_ms", "aggregation_version",
        "error", "attempted_at", "completed_at", "updated_at",
    ]
    values = [record.get(field) for field in fields]
    updates = ",".join(f"{field}=excluded.{field}" for field in fields
                       if field not in {"provider_id", "symbol", "timeframe", "session_date"})
    placeholders = ",".join("?" for _ in fields)
    with db_session() as conn:
        conn.execute(
            f"INSERT INTO historical_tick_bar_days ({','.join(fields)}) VALUES ({placeholders}) "
            f"ON CONFLICT(provider_id,symbol,timeframe,session_date) DO UPDATE SET {updates}", values,
        )


def build_tick_bars_range(symbol: str, start_date: date, end_date: date,
                          timeframes: list[str] | None = None,
                          provider_id: str = "dukascopy_s3", force_rebuild: bool = False) -> dict:
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    day_count = (end_date - start_date).days + 1
    if day_count > MAX_RANGE_DAYS:
        raise ValueError(f"A single tick-bar build is limited to {MAX_RANGE_DAYS} calendar days")
    selected = list(dict.fromkeys(timeframes or ["1m", "5m", "15m", "1h", "4h", "1d"]))
    invalid = [value for value in selected if value not in TIMEFRAME_MS]
    if invalid:
        raise ValueError(f"Unsupported timeframe(s): {', '.join(invalid)}")

    stats = {"symbol": symbol, "requested_days": day_count, "requested_timeframes": selected,
             "built": 0, "skipped": 0, "missing_source_days": 0,
             "no_valid_ticks": 0, "failed": 0, "bars": 0, "ticks": 0}
    now = lambda: datetime.now(timezone.utc).isoformat()

    for offset in range(day_count):
        session_date = start_date + timedelta(days=offset)
        source_manifest = get_tick_day(provider_id, symbol, session_date)
        if not source_manifest or source_manifest.get("status") != "COMPLETE":
            stats["missing_source_days"] += 1
            continue
        try:
            source_path = _safe_data_path(source_manifest.get("parquet_path") or "")
            if not source_path.is_file():
                raise ValueError("Source tick Parquet file is missing")
            source_hash = sha256_file(source_path)
            if source_hash != source_manifest.get("parquet_sha256"):
                raise ValueError("Source tick Parquet checksum does not match its SQLite manifest")
            if parquet_normalizer_version(source_path) != NORMALIZER_VERSION:
                raise ValueError(
                    "Source ticks use an older normalizer. Run scripts/rebuild-forex-tick-archive.py first."
                )
        except Exception as exc:
            stats["failed"] += len(selected)
            for timeframe in selected:
                upsert_tick_bar_day({
                    "provider_id": provider_id, "symbol": symbol, "timeframe": timeframe,
                    "session_date": session_date.isoformat(), "status": "FAILED",
                    "source_parquet_sha256": source_manifest.get("parquet_sha256"),
                    "parquet_path": None, "parquet_sha256": None, "tick_count": 0, "bar_count": 0,
                    "first_bucket_ts_ms": None, "last_bucket_ts_ms": None,
                    "aggregation_version": AGGREGATION_VERSION, "error": str(exc)[:2000],
                    "attempted_at": now(), "completed_at": None, "updated_at": now(),
                })
            continue

        for timeframe in selected:
            target_path = tick_bar_path(provider_id, symbol, timeframe, session_date)
            existing = None
            with db_session() as conn:
                row = conn.execute(
                    "SELECT * FROM historical_tick_bar_days WHERE provider_id=? AND symbol=? AND timeframe=? AND session_date=?",
                    (provider_id, symbol, timeframe, session_date.isoformat()),
                ).fetchone()
                existing = dict(row) if row else None
            if (not force_rebuild and existing
                    and existing.get("status") == "NO_VALID_TICKS"
                    and existing.get("source_parquet_sha256") == source_hash
                    and existing.get("aggregation_version") == AGGREGATION_VERSION):
                stats["no_valid_ticks"] += 1
                continue

            if not force_rebuild and existing and existing.get("status") == "COMPLETE" and target_path.is_file():
                try:
                    if (existing.get("source_parquet_sha256") == source_hash
                            and existing.get("aggregation_version") == AGGREGATION_VERSION
                            and existing.get("parquet_sha256") == sha256_file(target_path)):
                        stats["skipped"] += 1
                        stats["bars"] += int(existing.get("bar_count") or 0)
                        stats["ticks"] += int(existing.get("tick_count") or 0)
                        continue
                except OSError:
                    pass

            started = now()
            try:
                bars = aggregate_tick_day(source_path, provider_id, symbol, timeframe, session_date)
                if not bars:
                    upsert_tick_bar_day({
                        "provider_id": provider_id, "symbol": symbol, "timeframe": timeframe,
                        "session_date": session_date.isoformat(), "status": "NO_VALID_TICKS",
                        "source_parquet_sha256": source_hash, "parquet_path": None,
                        "parquet_sha256": None, "tick_count": 0, "bar_count": 0,
                        "first_bucket_ts_ms": None, "last_bucket_ts_ms": None,
                        "aggregation_version": AGGREGATION_VERSION, "error": None,
                        "attempted_at": started, "completed_at": now(), "updated_at": now(),
                    })
                    stats["no_valid_ticks"] += 1
                    continue
                output_hash = _write_bars_atomic(bars, target_path)
                tick_count = sum(int(item["tick_count"]) for item in bars)
                upsert_tick_bar_day({
                    "provider_id": provider_id, "symbol": symbol, "timeframe": timeframe,
                    "session_date": session_date.isoformat(), "status": "COMPLETE",
                    "source_parquet_sha256": source_hash,
                    "parquet_path": str(target_path.relative_to(config.DATA_DIR)),
                    "parquet_sha256": output_hash, "tick_count": tick_count,
                    "bar_count": len(bars), "first_bucket_ts_ms": bars[0]["bucket_start_ts_ms"],
                    "last_bucket_ts_ms": bars[-1]["bucket_start_ts_ms"],
                    "aggregation_version": AGGREGATION_VERSION, "error": None,
                    "attempted_at": started, "completed_at": now(), "updated_at": now(),
                })
                stats["built"] += 1
                stats["bars"] += len(bars)
                stats["ticks"] += tick_count
            except Exception as exc:
                upsert_tick_bar_day({
                    "provider_id": provider_id, "symbol": symbol, "timeframe": timeframe,
                    "session_date": session_date.isoformat(), "status": "FAILED",
                    "source_parquet_sha256": source_hash,
                    "parquet_path": None, "parquet_sha256": None, "tick_count": 0, "bar_count": 0,
                    "first_bucket_ts_ms": None, "last_bucket_ts_ms": None,
                    "aggregation_version": AGGREGATION_VERSION, "error": str(exc)[:2000],
                    "attempted_at": started, "completed_at": None, "updated_at": now(),
                })
                stats["failed"] += 1
    return stats


def get_tick_bar_coverage(provider_id: str = "dukascopy_s3") -> dict:
    """Return coverage for one provider; never combine unrelated OTC feeds."""
    provider_id = str(provider_id).strip()
    if not provider_id or len(provider_id) > 80:
        raise ValueError("provider_id must contain 1 to 80 characters")
    with db_session() as conn:
        rows = conn.execute(
            """SELECT symbol,timeframe,
                      SUM(CASE WHEN status='COMPLETE' THEN 1 ELSE 0 END) AS days_with_bars,
                      SUM(CASE WHEN status='COMPLETE' THEN bar_count ELSE 0 END) AS bar_count,
                      SUM(CASE WHEN status='COMPLETE' THEN tick_count ELSE 0 END) AS tick_count,
                      SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed_days,
                      MIN(CASE WHEN status='COMPLETE' THEN session_date END) AS first_date,
                      MAX(CASE WHEN status='COMPLETE' THEN session_date END) AS last_date
               FROM historical_tick_bar_days WHERE provider_id=? GROUP BY symbol,timeframe""",
            (provider_id,),
        ).fetchall()
    lookup = {(row["symbol"], row["timeframe"]): dict(row) for row in rows}
    items = []
    for instrument in get_instruments():
        for timeframe in TIMEFRAME_MS:
            row = lookup.get((instrument["symbol"], timeframe), {})
            items.append({
                "symbol": instrument["symbol"], "timeframe": timeframe,
                "days_with_bars": int(row.get("days_with_bars") or 0),
                "bar_count": int(row.get("bar_count") or 0),
                "tick_count": int(row.get("tick_count") or 0),
                "failed_days": int(row.get("failed_days") or 0),
                "first_date": row.get("first_date"), "last_date": row.get("last_date"),
            })
    return {
        "provider_id": provider_id,
        "aggregation_version": AGGREGATION_VERSION,
        "items": items,
        "summary": {
            "datasets_with_bars": sum(1 for item in items if item["bar_count"]),
            "days_with_bars": sum(item["days_with_bars"] for item in items),
            "bar_count": sum(item["bar_count"] for item in items),
            "tick_count": sum(item["tick_count"] for item in items),
            "failed_days": sum(item["failed_days"] for item in items),
        },
    }


def read_tick_bars(symbol: str, timeframe: str, start_date: date, end_date: date,
                   limit: int = 2_000, provider_id: str = "dukascopy_s3",
                   require_complete: bool = False) -> list[dict]:
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if (end_date - start_date).days + 1 > MAX_RESEARCH_RANGE_DAYS:
        raise ValueError(f"Tick-bar reads are limited to {MAX_RESEARCH_RANGE_DAYS} calendar days")
    limit = max(1, min(int(limit), 10_000))
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Tick research requires pyarrow. Install requirements.txt.") from exc

    output: list[dict] = []
    day_count = (end_date - start_date).days + 1
    if require_complete:
        with db_session() as conn:
            count_row = conn.execute(
                """SELECT COALESCE(SUM(bar_count),0) AS expected FROM historical_tick_bar_days
                   WHERE provider_id=? AND symbol=? AND timeframe=? AND status='COMPLETE'
                   AND session_date>=? AND session_date<=?""",
                (provider_id, symbol, timeframe, start_date.isoformat(), end_date.isoformat()),
            ).fetchone()
        expected = int(count_row["expected"] or 0)
        if expected > limit:
            raise ValueError(
                f"Selected range contains {expected} bars, above the safe limit of {limit}; "
                "narrow the date window so the backtest does not silently truncate data."
            )
    for offset in range(day_count):
        session_date = start_date + timedelta(days=offset)
        with db_session() as conn:
            manifest = conn.execute(
                "SELECT * FROM historical_tick_bar_days WHERE provider_id=? AND symbol=? AND timeframe=? AND session_date=? AND status='COMPLETE'",
                (provider_id, symbol, timeframe, session_date.isoformat()),
            ).fetchone()
        if not manifest:
            continue
        path = _safe_data_path(manifest["parquet_path"])
        if not path.is_file() or sha256_file(path) != manifest["parquet_sha256"]:
            raise ValueError(f"Tick bar archive is missing or corrupt for {symbol} {timeframe} {session_date}")
        if manifest["aggregation_version"] != AGGREGATION_VERSION:
            raise ValueError(f"Tick bars use an outdated aggregation version for {symbol} {timeframe} {session_date}; rebuild them.")
        parquet = pq.ParquetFile(path)
        required = {"provider_id", "symbol", "timeframe", "session_date", "aggregation_version",
                    "normalizer_version", "bucket_start_ts_ms", "bid_open", "ask_open",
                    "bid_close", "ask_close", "mid_close", "spread_mean", "tick_count"}
        missing = required.difference(parquet.schema_arrow.names)
        if missing:
            raise ValueError(f"Tick bar archive is missing required columns: {', '.join(sorted(missing))}")
        marker = next(parquet.iter_batches(batch_size=1, columns=["aggregation_version", "normalizer_version"]), None)
        if marker is None or marker.num_rows == 0:
            raise ValueError(f"Tick bar archive is empty for {symbol} {timeframe} {session_date}")
        if (marker.column(0)[0].as_py() != AGGREGATION_VERSION
                or marker.column(1)[0].as_py() != NORMALIZER_VERSION):
            raise ValueError(f"Tick bar archive version mismatch for {symbol} {timeframe} {session_date}; rebuild it.")
        for batch in parquet.iter_batches(batch_size=2_000):
            for record in batch.to_pylist():
                output.append(record)
                if len(output) >= limit:
                    return output
    return output
