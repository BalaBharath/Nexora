"""Bounded, resumable historical tick ingestion orchestration."""
from __future__ import annotations

from datetime import date, datetime, timezone, timedelta

from ..core import config
from ..domain.instruments import get_instrument
from ..providers.dukascopy_s3 import DukascopyS3Provider
from ..providers.historical import HistoricalTickProvider
from .tick_archive import (
    NORMALIZER_VERSION, get_tick_day, parquet_normalizer_version, parquet_tick_path,
    raw_tick_path, sha256_file, upsert_tick_day, write_bi5_parquet,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def assert_dukascopy_download_enabled() -> None:
    if not config.DUKASCOPY_S3_ENABLED:
        raise RuntimeError("Dukascopy downloads are disabled. Set NEXORA_DUKASCOPY_S3_ENABLED=true locally only after reviewing applicable terms.")
    if not config.DUKASCOPY_DATA_TERMS_CONFIRMED:
        raise RuntimeError("Data-use confirmation is required. Review Dukascopy's applicable terms first.")


def _archive_is_current(existing: dict | None, raw_path, parquet_path) -> bool:
    if not existing or existing.get("status") != "COMPLETE":
        return False
    if not raw_path.is_file() or not parquet_path.is_file():
        return False
    try:
        raw_hash = sha256_file(raw_path)
        parquet_hash = sha256_file(parquet_path)
        return (
            raw_hash == existing.get("raw_sha256")
            and parquet_hash == existing.get("parquet_sha256")
            and parquet_normalizer_version(parquet_path) == NORMALIZER_VERSION
        )
    except Exception:
        return False


def ingest_dukascopy_range(
    symbol: str,
    start_date: date,
    end_date: date,
    provider: HistoricalTickProvider | None = None,
    force_source_refresh: bool = False,
) -> dict:
    """Ingest one active pair over a bounded inclusive date range."""
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    day_count = (end_date - start_date).days + 1
    if day_count > 31:
        raise ValueError("A single ingestion request is limited to 31 calendar days")
    assert_dukascopy_download_enabled()
    provider = provider or DukascopyS3Provider()

    stats = {"symbol": symbol, "requested_days": day_count, "completed_days": 0,
             "skipped_days": 0, "no_data_days": 0, "no_ticks_days": 0,
             "failed_days": 0, "ticks": 0, "renormalized_days": 0}
    for day_offset in range(day_count):
        session_date = start_date + timedelta(days=day_offset)
        existing = get_tick_day(provider.provider_id, symbol, session_date)
        raw_path = raw_tick_path(symbol, session_date)
        parquet_path = parquet_tick_path(symbol, session_date)
        if not force_source_refresh and _archive_is_current(existing, raw_path, parquet_path):
            stats["skipped_days"] += 1
            stats["ticks"] += int(existing.get("tick_count") or 0)
            continue

        was_reprocess = raw_path.is_file() and not force_source_refresh
        base_record = {
            "provider_id": provider.provider_id, "symbol": symbol,
            "session_date": session_date.isoformat(), "status": "DOWNLOADING",
            "s3_key": provider.object_key(symbol, session_date),
            "raw_path": str(raw_path.relative_to(config.DATA_DIR)), "parquet_path": None,
            "raw_sha256": None, "parquet_sha256": None, "raw_size_bytes": 0,
            "tick_count": 0, "valid_tick_count": 0, "invalid_tick_count": 0,
            "first_event_ts_ms": None, "last_event_ts_ms": None, "etag": None,
            "error": None, "attempted_at": _now(), "completed_at": None, "updated_at": _now(),
        }
        upsert_tick_day(base_record)
        try:
            downloaded = provider.download_daily_file(
                symbol, session_date, raw_path, force_download=force_source_refresh
            )
            if downloaded is None:
                base_record.update({"status": "NO_DATA", "error": None,
                                    "completed_at": _now(), "updated_at": _now()})
                upsert_tick_day(base_record)
                stats["no_data_days"] += 1
                continue

            base_record.update({
                "status": "RAW_DOWNLOADED", "raw_path": str(raw_path.relative_to(config.DATA_DIR)),
                "raw_sha256": downloaded["sha256"], "raw_size_bytes": downloaded["size_bytes"],
                "etag": downloaded.get("etag"), "updated_at": _now(),
            })
            upsert_tick_day(base_record)
            decoded = write_bi5_parquet(raw_path, parquet_path, symbol, session_date,
                                        provider_id=provider.provider_id)
            final_status = "COMPLETE" if decoded["tick_count"] > 0 else "NO_TICKS"
            base_record.update({
                "status": final_status,
                "parquet_path": str(parquet_path.relative_to(config.DATA_DIR)) if decoded["parquet_path"] else None,
                "raw_sha256": downloaded["sha256"], "parquet_sha256": decoded["parquet_sha256"],
                "raw_size_bytes": downloaded["size_bytes"], "tick_count": decoded["tick_count"],
                "valid_tick_count": decoded["valid_tick_count"], "invalid_tick_count": decoded["invalid_tick_count"],
                "first_event_ts_ms": decoded["first_event_ts_ms"], "last_event_ts_ms": decoded["last_event_ts_ms"],
                "etag": downloaded.get("etag"), "error": None,
                "completed_at": _now(), "updated_at": _now(),
            })
            upsert_tick_day(base_record)
            if final_status == "COMPLETE":
                stats["completed_days"] += 1
                stats["ticks"] += decoded["tick_count"]
                if was_reprocess:
                    stats["renormalized_days"] += 1
            else:
                stats["no_ticks_days"] += 1
        except Exception as exc:
            base_record.update({"status": "FAILED", "error": str(exc)[:2000], "updated_at": _now()})
            if raw_path.is_file():
                base_record["raw_path"] = str(raw_path.relative_to(config.DATA_DIR))
                base_record["raw_size_bytes"] = raw_path.stat().st_size
                base_record["raw_sha256"] = sha256_file(raw_path)
            upsert_tick_day(base_record)
            stats["failed_days"] += 1
    return stats
