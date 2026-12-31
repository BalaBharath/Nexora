"""Local-only tick archive maintenance; never makes provider network calls."""
from __future__ import annotations

from datetime import date, datetime, timezone, timedelta

from ..core import config
from ..domain.instruments import get_instrument
from ..providers.dukascopy_s3 import DukascopyS3Provider
from .tick_archive import get_tick_day, parquet_tick_path, raw_tick_path, sha256_file, upsert_tick_day, write_bi5_parquet


def rebuild_tick_archive_from_raw(symbol: str, start_date: date, end_date: date) -> dict:
    """Re-normalize retained raw BI5 files using the current decoder without S3 access."""
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    days = (end_date - start_date).days + 1
    if days > 31:
        raise ValueError("A local archive rebuild is limited to 31 calendar days per invocation")

    stats = {"symbol": symbol, "requested_days": days, "rebuilt_days": 0,
             "missing_raw_days": 0, "empty_days": 0, "failed_days": 0, "ticks": 0}
    now = lambda: datetime.now(timezone.utc).isoformat()
    for offset in range(days):
        session_date = start_date + timedelta(days=offset)
        raw_path = raw_tick_path(symbol, session_date)
        parquet_path = parquet_tick_path(symbol, session_date)
        if not raw_path.is_file() or raw_path.stat().st_size == 0:
            stats["missing_raw_days"] += 1
            continue
        existing = get_tick_day("dukascopy_s3", symbol, session_date) or {}
        started = now()
        try:
            raw_hash = sha256_file(raw_path)
            result = write_bi5_parquet(raw_path, parquet_path, symbol, session_date, provider_id="dukascopy_s3")
            status = "COMPLETE" if result["tick_count"] else "NO_TICKS"
            upsert_tick_day({
                "provider_id": "dukascopy_s3", "symbol": symbol,
                "session_date": session_date.isoformat(), "status": status,
                "s3_key": existing.get("s3_key") or DukascopyS3Provider.object_key(symbol, session_date),
                "raw_path": str(raw_path.relative_to(config.DATA_DIR)),
                "parquet_path": str(parquet_path.relative_to(config.DATA_DIR)) if result["parquet_path"] else None,
                "raw_sha256": raw_hash, "parquet_sha256": result["parquet_sha256"],
                "raw_size_bytes": raw_path.stat().st_size,
                "tick_count": result["tick_count"], "valid_tick_count": result["valid_tick_count"],
                "invalid_tick_count": result["invalid_tick_count"],
                "first_event_ts_ms": result["first_event_ts_ms"],
                "last_event_ts_ms": result["last_event_ts_ms"],
                "etag": existing.get("etag"), "error": None,
                "attempted_at": started, "completed_at": now(), "updated_at": now(),
            })
            if status == "COMPLETE":
                stats["rebuilt_days"] += 1
                stats["ticks"] += result["tick_count"]
            else:
                stats["empty_days"] += 1
        except Exception as exc:
            upsert_tick_day({
                "provider_id": "dukascopy_s3", "symbol": symbol,
                "session_date": session_date.isoformat(), "status": "FAILED",
                "s3_key": existing.get("s3_key") or DukascopyS3Provider.object_key(symbol, session_date),
                "raw_path": str(raw_path.relative_to(config.DATA_DIR)),
                "parquet_path": None, "raw_sha256": sha256_file(raw_path),
                "parquet_sha256": None, "raw_size_bytes": raw_path.stat().st_size,
                "tick_count": 0, "valid_tick_count": 0, "invalid_tick_count": 0,
                "first_event_ts_ms": None, "last_event_ts_ms": None,
                "etag": existing.get("etag"), "error": str(exc)[:2000],
                "attempted_at": started, "completed_at": None, "updated_at": now(),
            })
            stats["failed_days"] += 1
    return stats
