"""Resumable, bounded orchestration for Nexora's historical Forex data pipeline.

This module deliberately composes the existing Dukascopy ingestion, tick-bar
aggregation and point-in-time import services. It does not introduce another
provider, alter source records, or enable broker execution.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from ..core import config
from ..domain.instruments import get_instruments, get_instrument
from .data_operations import get_data_operations_summary, import_tick_archive_batch_to_pit
from .tick_bars import MAX_RANGE_DAYS, TIMEFRAME_MS, build_tick_bars_range
from .tick_ingestion import assert_dukascopy_download_enabled, ingest_dukascopy_range

PROVIDER_ID = "dukascopy_s3"
MAX_PIPELINE_DAYS = 36_525
MAX_PIT_BARS_PER_PAIR = 10_000
DEFAULT_TIMEFRAMES = ("1m", "5m", "15m", "30m", "1h", "4h", "1d")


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


def split_date_range(start_date: date, end_date: date, max_days: int = MAX_RANGE_DAYS) -> list[tuple[date, date]]:
    """Split an inclusive date range into bounded, non-overlapping chunks."""
    if not isinstance(start_date, date) or not isinstance(end_date, date):
        raise ValueError("start_date and end_date must be datetime.date values")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if end_date - start_date >= timedelta(days=MAX_PIPELINE_DAYS):
        raise ValueError(f"A pipeline range cannot exceed {MAX_PIPELINE_DAYS} calendar days")
    if not 1 <= int(max_days) <= MAX_RANGE_DAYS:
        raise ValueError(f"max_days must be between 1 and {MAX_RANGE_DAYS}")
    chunks: list[tuple[date, date]] = []
    cursor = start_date
    while cursor <= end_date:
        chunk_end = min(end_date, cursor + timedelta(days=int(max_days) - 1))
        chunks.append((cursor, chunk_end))
        cursor = chunk_end + timedelta(days=1)
    return chunks


def pit_chunk_days(timeframe: str) -> int:
    """Return a safe PIT batch size under the existing 10,000-bar/pair guard."""
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    bars_per_day = 86_400_000 / TIMEFRAME_MS[timeframe]
    max_days_for_bar_guard = max(1, int(MAX_PIT_BARS_PER_PAIR // bars_per_day))
    return min(MAX_RANGE_DAYS, max_days_for_bar_guard)


def _weekday_count(start_date: date, end_date: date) -> int:
    return sum(
        1 for offset in range((end_date - start_date).days + 1)
        if (start_date + timedelta(days=offset)).weekday() < 5
    )


def _storage_preflight(symbols: list[str], start_date: date, end_date: date) -> dict[str, Any]:
    """Estimate local raw+Parquet growth only from real completed archive samples."""
    try:
        summary = get_data_operations_summary(PROVIDER_ID)
        available = summary.get("storage", {}).get("free_bytes_on_data_volume")
        samples = {
            row.get("symbol"): row
            for row in summary.get("historical_ticks", {}).get("symbols", [])
        }
        weekdays = _weekday_count(start_date, end_date)
        per_symbol = []
        total = 0
        complete = True
        for symbol in symbols:
            sample = samples.get(symbol, {})
            raw = sample.get("average_raw_bytes_per_complete_day")
            parquet = sample.get("average_parquet_bytes_per_complete_day")
            estimate = int((raw + parquet) * weekdays) if raw is not None and parquet is not None else None
            if estimate is None:
                complete = False
            else:
                total += estimate
            per_symbol.append({"symbol": symbol, "estimated_bytes": estimate,
                               "sample_days": int(sample.get("sample_days_for_estimate") or 0)})
        return {
            "free_bytes": int(available) if available is not None else None,
            "weekday_count_estimate": weekdays,
            "estimated_raw_plus_parquet_bytes": total if complete else None,
            "estimate_complete_for_all_selected_pairs": complete,
            "estimates_by_symbol": per_symbol,
            "estimate_note": "Estimate uses this machine's paired raw-BI5 and normalized-Parquet samples only. It is not a provider guarantee and excludes SQLite, derived bars, news and temporary files.",
        }
    except Exception as exc:
        return {
            "free_bytes": None,
            "weekday_count_estimate": _weekday_count(start_date, end_date),
            "estimated_raw_plus_parquet_bytes": None,
            "estimate_complete_for_all_selected_pairs": False,
            "estimates_by_symbol": [],
            "estimate_note": f"Storage estimate unavailable: {type(exc).__name__}: {str(exc)[:300]}",
        }


def build_data_pipeline_plan(
    *,
    symbols: list[str],
    start_date: date,
    end_date: date,
    timeframes: list[str] | tuple[str, ...] = DEFAULT_TIMEFRAMES,
    provider_id: str = PROVIDER_ID,
    include_pit: bool = False,
) -> dict[str, Any]:
    """Build a zero-network plan for any bounded date range."""
    selected_symbols = _normalise_symbols(symbols)
    selected_timeframes = _normalise_timeframes(timeframes)
    if provider_id != PROVIDER_ID:
        raise ValueError("Historical tick acquisition currently supports dukascopy_s3 only")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    total_days = (end_date - start_date).days + 1
    if total_days > MAX_PIPELINE_DAYS:
        raise ValueError(f"A pipeline range cannot exceed {MAX_PIPELINE_DAYS} calendar days")

    acquisition_chunks = split_date_range(start_date, end_date, MAX_RANGE_DAYS)
    bar_chunks = split_date_range(start_date, end_date, MAX_RANGE_DAYS)
    pit_batches: list[dict[str, Any]] = []
    if include_pit:
        for timeframe in selected_timeframes:
            for chunk_start, chunk_end in split_date_range(
                start_date, end_date, pit_chunk_days(timeframe)
            ):
                pit_batches.append({
                    "timeframe": timeframe,
                    "start_date": chunk_start.isoformat(),
                    "end_date": chunk_end.isoformat(),
                    "calendar_days": (chunk_end - chunk_start).days + 1,
                    "maximum_bars_per_pair": ((chunk_end - chunk_start).days + 1)
                    * 86_400_000 // TIMEFRAME_MS[timeframe],
                })

    capacity = _storage_preflight(selected_symbols, start_date, end_date)
    return {
        "provider_id": provider_id,
        "symbols": selected_symbols,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "calendar_days": total_days,
        "timeframes": selected_timeframes,
        "acquisition_batches": [
            {"start_date": left.isoformat(), "end_date": right.isoformat(),
             "calendar_days": (right - left).days + 1}
            for left, right in acquisition_chunks
        ],
        "bar_build_batches": [
            {"start_date": left.isoformat(), "end_date": right.isoformat(),
             "calendar_days": (right - left).days + 1}
            for left, right in bar_chunks
        ],
        "maximum_s3_daily_objects_across_window_if_present": len(selected_symbols) * total_days,
        "maximum_download_tasks": len(selected_symbols) * len(acquisition_chunks),
        "maximum_bar_build_tasks": len(selected_symbols) * len(bar_chunks),
        "pit_batches": pit_batches,
        "maximum_pit_tasks": len(selected_symbols) * len(pit_batches),
        "storage_preflight": capacity,
        "network_requests_in_plan": 0,
        "download_started": False,
        "resume_semantics": "Rerunning is safe: existing completed daily tick manifests and completed derived-bar manifests are verified and skipped by their existing idempotent services.",
        "notes": [
            "Daily missing objects can be normal for weekends and provider holidays; Nexora reports NO_DATA separately from FAILED.",
            "A completed manifest does not imply uninterrupted market ticks. Review per-day valid/invalid counts and gaps.",
            "All timeseries partitions and aggregation buckets are UTC-aligned.",
            "The point-in-time import contains MID OHLC only. Quote-side bid/ask tick bars remain the source for spread-aware research.",
            "PIT source availability is reconstructed as bar close plus the configured delay; it is not historical Nexora observation time or proof of publication time.",
        ],
    }


def _write_run_report(report: dict[str, Any]) -> str:
    root = Path(config.DATA_DIR).resolve()
    target_dir = root / "pipeline_runs"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{report['run_id']}.json"
    temporary = target.with_suffix(".json.part")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    temporary.replace(target)
    return str(target)


def run_data_pipeline(
    *,
    symbols: list[str],
    start_date: date,
    end_date: date,
    timeframes: list[str] | tuple[str, ...] = DEFAULT_TIMEFRAMES,
    provider_id: str = PROVIDER_ID,
    download_history: bool = False,
    prepare_pit: bool = False,
    acknowledge_requester_pays: bool = False,
    confirm_data_rights: bool = False,
    acknowledge_storage_risk: bool = False,
    source_delay_seconds: float = 1.0,
    on_step: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run download (optional), local timeframe build and optional PIT import.

    The provider download remains doubly gated: explicit function flags and
    the existing local .env settings must both be present.
    """
    selected_symbols = _normalise_symbols(symbols)
    selected_timeframes = _normalise_timeframes(timeframes)
    plan = build_data_pipeline_plan(
        symbols=selected_symbols, start_date=start_date, end_date=end_date,
        timeframes=selected_timeframes, provider_id=provider_id, include_pit=prepare_pit,
    )
    if download_history:
        if end_date >= datetime.now(timezone.utc).date():
            raise ValueError("Historical downloads must end before the current UTC date; use the live recorder for current-day data")
        if not acknowledge_requester_pays or not confirm_data_rights:
            raise ValueError("Downloads require both Requester Pays and data-rights acknowledgements")
        capacity = plan["storage_preflight"]
        if not acknowledge_storage_risk:
            raise ValueError(
                "Historical ticks, normalized Parquet and derived timeframe bars can consume substantial disk space. "
                "Review free space and the estimate (which excludes derived bars and temporary files), "
                "then pass --acknowledge-storage-risk to proceed."
            )
        free = capacity.get("free_bytes")
        estimate = capacity.get("estimated_raw_plus_parquet_bytes")
        if free is not None and estimate is not None and estimate >= int(free * 0.95):
            raise ValueError(
                "The sampled raw+Parquet estimate is at least 95% of reported free disk space. "
                "Free more disk space or choose a smaller date range; the pipeline will not start this download."
            )
        # Existing service checks both NEXORA_DUKASCOPY_S3_ENABLED and
        # NEXORA_DUKASCOPY_DATA_TERMS_CONFIRMED before any provider call.
        assert_dukascopy_download_enabled()
    if not 0 <= float(source_delay_seconds) <= 3600:
        raise ValueError("source_delay_seconds must be between 0 and 3600")

    run_id = str(uuid4())
    report: dict[str, Any] = {
        "run_id": run_id,
        "status": "RUNNING",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "provider_id": provider_id,
        "symbols": selected_symbols,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "timeframes": selected_timeframes,
        "download_requested": bool(download_history),
        "point_in_time_preparation_requested": bool(prepare_pit),
        "plan": plan,
        "download_results": [],
        "bar_build_results": [],
        "pit_import_results": [],
        "errors": [],
    }
    manifest_path = _write_run_report(report)

    def checkpoint(stage: str, item: dict[str, Any]) -> None:
        item = {"stage": stage, **item}
        if on_step:
            on_step(item)
        report.setdefault("progress_events", []).append(item)
        report["updated_at"] = datetime.now(timezone.utc).isoformat()
        nonlocal manifest_path
        manifest_path = _write_run_report(report)

    acquisition_chunks = split_date_range(start_date, end_date, MAX_RANGE_DAYS)
    if download_history:
        for chunk_start, chunk_end in acquisition_chunks:
            for symbol in selected_symbols:
                try:
                    result = ingest_dukascopy_range(symbol, chunk_start, chunk_end)
                    report["download_results"].append({
                        "symbol": symbol, "start_date": chunk_start.isoformat(),
                        "end_date": chunk_end.isoformat(), "status": "COMPLETED" if not result.get("failed_days") else "PARTIAL",
                        **result,
                    })
                except Exception as exc:
                    result = {"symbol": symbol, "start_date": chunk_start.isoformat(),
                              "end_date": chunk_end.isoformat(), "status": "FAILED",
                              "error": f"{type(exc).__name__}: {str(exc)[:1000]}"}
                    report["download_results"].append(result)
                    report["errors"].append(result)
                checkpoint("DOWNLOAD", report["download_results"][-1])
    else:
        checkpoint("DOWNLOAD", {"status": "SKIPPED_LOCAL_ARCHIVE_ONLY", "network_requests": 0})

    # Reuse bounded local aggregation; all seven pairs are processed serially
    # to keep memory and S3 request concurrency low on the user's laptop.
    for chunk_start, chunk_end in acquisition_chunks:
        for symbol in selected_symbols:
            try:
                result = build_tick_bars_range(
                    symbol, chunk_start, chunk_end, selected_timeframes,
                    provider_id=provider_id,
                )
                item = {
                    "symbol": symbol, "start_date": chunk_start.isoformat(),
                    "end_date": chunk_end.isoformat(),
                    "status": "COMPLETED" if not result.get("failed") else "PARTIAL",
                    **result,
                }
            except Exception as exc:
                item = {"symbol": symbol, "start_date": chunk_start.isoformat(),
                        "end_date": chunk_end.isoformat(), "status": "FAILED",
                        "error": f"{type(exc).__name__}: {str(exc)[:1000]}"}
                report["errors"].append(item)
            report["bar_build_results"].append(item)
            checkpoint("BUILD_BARS", item)

    if prepare_pit:
        for timeframe in selected_timeframes:
            for chunk_start, chunk_end in split_date_range(
                start_date, end_date, pit_chunk_days(timeframe)
            ):
                for symbol in selected_symbols:
                    try:
                        result = import_tick_archive_batch_to_pit(
                            symbols=[symbol], timeframe=timeframe,
                            start_date=chunk_start, end_date=chunk_end,
                            provider_id=provider_id,
                            source_delay_seconds=float(source_delay_seconds),
                        )
                        failed = any(item.get("status") == "FAILED" for item in result.get("results", []))
                        item = {
                            "symbol": symbol, "timeframe": timeframe,
                            "start_date": chunk_start.isoformat(), "end_date": chunk_end.isoformat(),
                            "status": "PARTIAL" if failed else "COMPLETED", **result,
                        }
                    except Exception as exc:
                        item = {"symbol": symbol, "timeframe": timeframe,
                                "start_date": chunk_start.isoformat(), "end_date": chunk_end.isoformat(),
                                "status": "FAILED", "error": f"{type(exc).__name__}: {str(exc)[:1000]}"}
                        report["errors"].append(item)
                    report["pit_import_results"].append(item)
                    checkpoint("IMPORT_PIT", item)
    else:
        checkpoint("IMPORT_PIT", {"status": "SKIPPED_NOT_REQUESTED", "network_requests": 0})

    all_items = report["download_results"] + report["bar_build_results"] + report["pit_import_results"]
    failures = any(item.get("status") in {"FAILED", "PARTIAL"} for item in all_items)
    warnings = any(
        int(item.get("no_data_days") or 0) > 0
        or int(item.get("missing_source_days") or 0) > 0
        or int(item.get("no_valid_ticks") or 0) > 0
        for item in all_items
    )
    report["status"] = "PARTIAL" if failures else "COMPLETED_WITH_GAPS_OR_NO_DATA" if warnings else "COMPLETED"
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    report["manifest_path"] = str(Path(config.DATA_DIR).resolve() / "pipeline_runs" / f"{run_id}.json")
    _write_run_report(report)
    return report
