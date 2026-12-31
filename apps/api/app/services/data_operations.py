"""Local archive coverage, storage accounting and safe acquisition planning.

This module never calls a data provider. It inspects Nexora's local archives and
returns a dry-run estimate; actual Dukascopy downloads remain an explicit CLI
operation protected by the existing Requester Pays and data-rights gates.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import os
import shutil
import sqlite3
from typing import Any

from ..core import config
from ..core.database import db_session
from ..domain.instruments import get_instruments, get_instrument

MAX_PLAN_CALENDAR_DAYS = 31
ACTIVE_SYMBOLS = tuple(item["symbol"] for item in get_instruments())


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


def _file_sizes(root: Path) -> tuple[int, int]:
    """Return bytes and file count without following directory symlinks."""
    total = count = 0
    if not root.exists() or not root.is_dir():
        return total, count
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(current) / name).is_symlink()]
        for name in files:
            path = Path(current) / name
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                total += path.stat().st_size
                count += 1
            except OSError:
                continue
    return total, count


def _bytes_at(value: str | Path | None) -> int:
    path = _safe_data_path(value)
    try:
        return path.stat().st_size if path and path.is_file() else 0
    except OSError:
        return 0


def _archive_rows(provider_id: str) -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            """SELECT symbol,session_date,status,raw_size_bytes,tick_count,
                      valid_tick_count,invalid_tick_count,raw_path,parquet_path
               FROM historical_tick_days WHERE provider_id=? ORDER BY session_date,symbol""",
            (provider_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_data_operations_summary(provider_id: str = "dukascopy_s3") -> dict[str, Any]:
    provider_id = str(provider_id).strip()
    if not provider_id or len(provider_id) > 80:
        raise ValueError("provider_id must contain 1 to 80 characters")

    data_root = Path(config.DATA_DIR).resolve()
    category_roots = {
        "raw_tick_archive": data_root / "raw_ticks",
        "normalized_tick_archive": data_root / "ticks",
        "derived_tick_bars": data_root / "tick_bars",
        "raw_news_archives": data_root / "news",
    }
    categories: dict[str, dict[str, int]] = {}
    for name, root in category_roots.items():
        size, count = _file_sizes(root)
        categories[name] = {"bytes": size, "files": count}

    database_path = Path(config.DB_PATH)
    db_bytes = 0
    db_files = 0
    for candidate in (database_path, Path(str(database_path) + "-wal"), Path(str(database_path) + "-shm")):
        try:
            if candidate.is_file():
                db_bytes += candidate.stat().st_size
                db_files += 1
        except OSError:
            pass
    categories["sqlite_database_and_sidecars"] = {"bytes": db_bytes, "files": db_files}

    # Total DATA_DIR bytes, with a single traversal. This is intentionally a
    # local disk inspection only; no files are opened or changed.
    total_bytes, total_files = _file_sizes(data_root)
    categorized = sum(item["bytes"] for item in categories.values())
    categories["other_data"] = {
        "bytes": max(0, total_bytes - categorized),
        "files": max(0, total_files - sum(item["files"] for item in categories.values())),
    }

    rows = _archive_rows(provider_id)
    by_symbol: dict[str, dict[str, Any]] = {
        symbol: {
            "symbol": symbol, "complete_days": 0, "no_data_days": 0,
            "no_ticks_days": 0, "failed_days": 0, "tick_count": 0,
            "valid_tick_count": 0, "invalid_tick_count": 0,
            "raw_bytes": 0, "normalized_parquet_bytes": 0,
            "missing_archive_file_days": 0,
            "first_date": None, "last_date": None,
            "sample_days_for_estimate": 0,
        }
        for symbol in ACTIVE_SYMBOLS
    }
    for row in rows:
        item = by_symbol.get(row["symbol"])
        if item is None:
            continue
        status = str(row.get("status") or "").upper()
        if status == "COMPLETE":
            item["complete_days"] += 1
            item["tick_count"] += int(row.get("tick_count") or 0)
            item["valid_tick_count"] += int(row.get("valid_tick_count") or 0)
            item["invalid_tick_count"] += int(row.get("invalid_tick_count") or 0)
            # Count only paired raw+normalized files as a size-estimation
            # sample. Missing files must not turn into a fabricated 0-byte rate.
            raw_size = _bytes_at(row.get("raw_path"))
            parquet_size = _bytes_at(row.get("parquet_path"))
            if raw_size > 0 and parquet_size > 0:
                item["raw_bytes"] += raw_size
                item["normalized_parquet_bytes"] += parquet_size
                item["sample_days_for_estimate"] += 1
            else:
                item["missing_archive_file_days"] += 1
            session_date = row.get("session_date")
            if session_date:
                item["first_date"] = min(item["first_date"], session_date) if item["first_date"] else session_date
                item["last_date"] = max(item["last_date"], session_date) if item["last_date"] else session_date
        elif status == "NO_DATA":
            item["no_data_days"] += 1
        elif status == "NO_TICKS":
            item["no_ticks_days"] += 1
        elif status == "FAILED":
            item["failed_days"] += 1

    archive_samples = []
    for item in by_symbol.values():
        sample_days = item["sample_days_for_estimate"]
        item["average_raw_bytes_per_complete_day"] = (
            round(item["raw_bytes"] / sample_days) if sample_days else None
        )
        item["average_parquet_bytes_per_complete_day"] = (
            round(item["normalized_parquet_bytes"] / sample_days) if sample_days else None
        )
        archive_samples.append(item)

    try:
        with db_session() as conn:
            fact_rows = conn.execute(
                "SELECT fact_type,source_name,COUNT(*) AS records FROM pit_facts GROUP BY fact_type,source_name"
            ).fetchall()
            pit_bars = int(conn.execute("SELECT COUNT(*) AS n FROM pit_bars").fetchone()["n"])
            gkg_facts = int(conn.execute(
                "SELECT COUNT(*) AS n FROM pit_facts WHERE source_name='gdelt_gkg'"
            ).fetchone()["n"])
            doc_facts = int(conn.execute(
                "SELECT COUNT(*) AS n FROM pit_facts WHERE source_name='gdelt_doc'"
            ).fetchone()["n"])
    except sqlite3.OperationalError:
        fact_rows, pit_bars, gkg_facts, doc_facts = [], 0, 0, 0

    try:
        free_bytes = shutil.disk_usage(data_root).free
    except OSError:
        free_bytes = None

    sampled = [item for item in by_symbol.values() if item["sample_days_for_estimate"]]
    # Estimated seven-pair daily footprint is only calculated for pairs with
    # paired raw+Parquet samples. A COMPLETE manifest with missing files is
    # coverage metadata, not a valid size sample.
    estimated_raw_daily = sum(
        item["average_raw_bytes_per_complete_day"] or 0 for item in sampled
    )
    estimated_parquet_daily = sum(
        item["average_parquet_bytes_per_complete_day"] or 0 for item in sampled
    )
    sampled_symbols = len(sampled)

    return {
        "provider_id": provider_id,
        "data_directory": str(data_root),
        "storage": {
            "total_bytes": total_bytes, "total_files": total_files,
            "free_bytes_on_data_volume": free_bytes,
            "categories": categories,
        },
        "historical_ticks": {
            "symbols": archive_samples,
            "symbols_with_completed_days": sampled_symbols,
            "completed_days_across_pairs": sum(x["complete_days"] for x in by_symbol.values()),
            "tick_count": sum(x["tick_count"] for x in by_symbol.values()),
            "valid_tick_count": sum(x["valid_tick_count"] for x in by_symbol.values()),
            "invalid_tick_count": sum(x["invalid_tick_count"] for x in by_symbol.values()),
            "sampled_pairs_raw_bytes_per_weekday": estimated_raw_daily,
            "sampled_pairs_parquet_bytes_per_weekday": estimated_parquet_daily,
            "daily_estimate_complete_for_all_seven_pairs": sampled_symbols == len(ACTIVE_SYMBOLS),
        },
        "point_in_time": {
            "facts": sum(int(row["records"]) for row in fact_rows),
            "bars": pit_bars,
            "facts_by_type_and_source": [dict(row) for row in fact_rows],
            "gdelt_gkg_facts": gkg_facts,
            "gdelt_doc_facts": doc_facts,
        },
        "network_requests_made": 0,
        "notes": [
            "This report only inspects local files and SQLite metadata; it does not contact Dukascopy, GDELT or FRED.",
            "Daily size estimates use only completed manifest days where both raw BI5 and normalized Parquet files still exist locally; missing files are not treated as zero-byte samples.",
            "Daily size estimates do not guarantee future provider file sizes.",
            "Forex weekday counts exclude weekends but do not model provider holidays or missing daily objects.",
            "Tick quote-volume fields are source quote amounts, not consolidated traded volume or order-book depth.",
        ],
    }


def plan_tick_download(symbols: list[str], start_date: date, end_date: date,
                       provider_id: str = "dukascopy_s3") -> dict[str, Any]:
    provider_id = str(provider_id).strip()
    if provider_id != "dukascopy_s3":
        raise ValueError("The current explicit historical download planner supports Dukascopy S3 only")
    selected = list(dict.fromkeys(str(item).upper().replace("/", "").strip() for item in symbols))
    if not selected or len(selected) > len(ACTIVE_SYMBOLS):
        raise ValueError("Select between one and seven unique active Forex pairs")
    invalid = [symbol for symbol in selected if not get_instrument(symbol)]
    if invalid:
        raise ValueError(f"Unsupported Forex pair(s): {', '.join(invalid)}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    calendar_days = (end_date - start_date).days + 1
    if calendar_days > MAX_PLAN_CALENDAR_DAYS:
        raise ValueError(f"A single acquisition plan is limited to {MAX_PLAN_CALENDAR_DAYS} calendar days")

    weekdays = sum(1 for offset in range(calendar_days)
                   if (start_date + timedelta(days=offset)).weekday() < 5)
    summary = get_data_operations_summary(provider_id)
    lookup = {item["symbol"]: item for item in summary["historical_ticks"]["symbols"]}
    estimate_by_symbol = []
    estimated_bytes = 0
    fully_estimable = True
    for symbol in selected:
        sample = lookup.get(symbol, {})
        raw_rate = sample.get("average_raw_bytes_per_complete_day")
        parquet_rate = sample.get("average_parquet_bytes_per_complete_day")
        if raw_rate is None or parquet_rate is None:
            fully_estimable = False
            pair_bytes = None
        else:
            pair_bytes = int((raw_rate + parquet_rate) * weekdays)
            estimated_bytes += pair_bytes
        estimate_by_symbol.append({
            "symbol": symbol,
            "sample_complete_days": int(sample.get("complete_days") or 0),
            "estimated_raw_bytes": int(raw_rate * weekdays) if raw_rate is not None else None,
            "estimated_parquet_bytes": int(parquet_rate * weekdays) if parquet_rate is not None else None,
            "estimated_combined_bytes": pair_bytes,
        })

    return {
        "provider_id": provider_id,
        "symbols": selected,
        "start_date": start_date.isoformat(), "end_date": end_date.isoformat(),
        "calendar_days": calendar_days,
        "weekday_count_estimate": weekdays,
        "maximum_daily_objects_if_every_calendar_day_exists": len(selected) * calendar_days,
        "weekday_object_estimate": len(selected) * weekdays,
        "estimated_raw_plus_parquet_bytes": estimated_bytes if fully_estimable else None,
        "estimated_size_is_complete_for_all_selected_pairs": fully_estimable,
        "estimates_by_symbol": estimate_by_symbol,
        "network_requests_made": 0,
        "download_started": False,
        "requester_pays_warning": "Dukascopy S3 is Requester Pays. AWS request and data-transfer charges may apply; this plan does not estimate AWS billing.",
        "next_step": "Review provider data-use terms and AWS pricing. Actual downloads remain a separate explicit CLI action with both existing acknowledgement gates.",
    }


def import_tick_archive_batch_to_pit(*, symbols: list[str], timeframe: str,
                                     start_date: date, end_date: date,
                                     provider_id: str = "dukascopy_s3",
                                     source_delay_seconds: float = 1.0) -> dict[str, Any]:
    """Import existing local tick-derived bars into PIT, without provider I/O."""
    from .point_in_time import import_tick_archive_range
    from .tick_bars import TIMEFRAME_MS

    selected = list(dict.fromkeys(str(item).upper().replace("/", "").strip() for item in symbols))
    if not selected or len(selected) > len(ACTIVE_SYMBOLS):
        raise ValueError("Select between one and seven unique active Forex pairs")
    invalid = [symbol for symbol in selected if not get_instrument(symbol)]
    if invalid:
        raise ValueError(f"Unsupported Forex pair(s): {', '.join(invalid)}")
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    calendar_days = (end_date - start_date).days + 1
    if calendar_days > MAX_PLAN_CALENDAR_DAYS:
        raise ValueError(f"A batch PIT import is limited to {MAX_PLAN_CALENDAR_DAYS} calendar days")
    max_bars = calendar_days * 86_400_000 // TIMEFRAME_MS[timeframe]
    if max_bars > 10_000:
        raise ValueError(
            f"The selected range could contain {max_bars} {timeframe} bars per pair, above the 10,000-bar safety limit. Narrow the dates or select a higher timeframe."
        )
    delay = float(source_delay_seconds)
    if not 0 <= delay <= 3600:
        raise ValueError("source_delay_seconds must be between 0 and 3600")

    results = []
    for symbol in selected:
        try:
            result = import_tick_archive_range(
                symbol, timeframe, start_date.isoformat(), end_date.isoformat(),
                provider_id, delay,
            )
            results.append({"symbol": symbol, "status": "COMPLETED", **result})
        except Exception as exc:
            results.append({"symbol": symbol, "status": "FAILED", "error": str(exc)[:1000]})
    return {
        "provider_id": provider_id, "timeframe": timeframe,
        "start_date": start_date.isoformat(), "end_date": end_date.isoformat(),
        "source_delay_seconds": delay,
        "symbols_requested": selected,
        "rows_inserted": sum(int(item.get("rows_inserted") or 0) for item in results),
        "duplicates_ignored": sum(int(item.get("duplicates_ignored") or 0) for item in results),
        "results": results,
        "network_requests_made": 0,
        "note": "Imported only complete local tick-derived mid-price bars. This does not download data and does not add bid/ask fields to the PIT candle table. Availability is reconstructed from bar close plus the configured delay.",
    }
