"""Read-only planning and full-range quality audit for Nexora's local Forex archive.

This module does not download provider data, initialize the database, mutate SQLite,
rewrite archives, or submit paper/broker orders. Long-range audits call the existing
31-day quality checker sequentially so memory use stays bounded on a local laptop.
"""
from __future__ import annotations

import json
import os
import sqlite3
import shutil
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from ..core import config
from ..domain.instruments import get_instrument, get_instruments
from .data_quality import audit_historical_tick_archive
from .tick_bars import TIMEFRAME_MS

PROVIDER_ID = "dukascopy_s3"
MAX_RANGE_DAYS = 36_525
AUDIT_CHUNK_DAYS = 31
SAMPLE_DAYS_PER_DATASET = 90
DEFAULT_SYMBOLS = tuple(item["symbol"] for item in get_instruments())
DEFAULT_TIMEFRAMES = tuple(TIMEFRAME_MS)


def _normalise_symbols(symbols: list[str] | tuple[str, ...]) -> list[str]:
    selected = list(dict.fromkeys(str(item).upper().replace("/", "").strip() for item in symbols))
    if not selected or len(selected) > len(DEFAULT_SYMBOLS):
        raise ValueError("Select between one and seven unique active Forex pairs.")
    invalid = [item for item in selected if not get_instrument(item)]
    if invalid:
        raise ValueError("Unsupported Forex pair(s): " + ", ".join(invalid))
    return selected


def _normalise_timeframes(timeframes: list[str] | tuple[str, ...]) -> list[str]:
    selected = list(dict.fromkeys(str(item).strip() for item in timeframes))
    if not selected:
        raise ValueError("Select at least one timeframe.")
    invalid = [item for item in selected if item not in TIMEFRAME_MS]
    if invalid:
        raise ValueError("Unsupported timeframe(s): " + ", ".join(invalid))
    return selected


def _validate_scope(start_date: date, end_date: date, provider_id: str) -> None:
    if not isinstance(start_date, date) or not isinstance(end_date, date):
        raise ValueError("start_date and end_date must be date values.")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date.")
    if (end_date - start_date).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"A range cannot exceed {MAX_RANGE_DAYS} calendar days.")
    if str(provider_id).strip() != PROVIDER_ID:
        raise ValueError(f"Historical tick readiness currently supports {PROVIDER_ID} only.")


def split_audit_range(start_date: date, end_date: date,
                      max_days: int = AUDIT_CHUNK_DAYS) -> list[tuple[date, date]]:
    """Split an inclusive date range into non-overlapping, bounded audit chunks."""
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date.")
    if not 1 <= int(max_days) <= AUDIT_CHUNK_DAYS:
        raise ValueError(f"max_days must be between 1 and {AUDIT_CHUNK_DAYS}.")
    chunks: list[tuple[date, date]] = []
    cursor = start_date
    while cursor <= end_date:
        chunk_end = min(end_date, cursor + timedelta(days=int(max_days) - 1))
        chunks.append((cursor, chunk_end))
        cursor = chunk_end + timedelta(days=1)
    return chunks


def _weekday_count(start_date: date, end_date: date) -> int:
    return sum(
        1 for offset in range((end_date - start_date).days + 1)
        if (start_date + timedelta(days=offset)).weekday() < 5
    )


def _data_root() -> Path:
    return Path(config.DATA_DIR).resolve()


def _safe_archive_file(value: str | Path | None) -> Path | None:
    """Resolve only regular, non-symlink files contained by the configured data root."""
    if not value:
        return None
    root = _data_root()
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        if candidate.is_symlink():
            return None
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if resolved == root or root not in resolved.parents or not resolved.is_file():
        return None
    return resolved


def _read_only_connection() -> sqlite3.Connection:
    """Open the existing application database in strict SQLite read-only mode."""
    database_path = Path(config.DB_PATH).resolve()
    if not database_path.is_file():
        raise RuntimeError(f"Nexora database does not exist yet: {database_path}")
    try:
        connection = sqlite3.connect(
            database_path.as_uri() + "?mode=ro", uri=True, timeout=30,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection
    except sqlite3.Error as exc:
        raise RuntimeError("Could not open Nexora's existing database in read-only mode.") from exc


def _complete_samples(connection: sqlite3.Connection, *, provider_id: str,
                      symbols: list[str], timeframes: list[str]) -> tuple[dict, dict, dict]:
    """Measure recent on-disk sizes; absent/unsafe files are never zero-byte samples."""
    raw_samples: dict[str, list[int]] = {symbol: [] for symbol in symbols}
    tick_samples: dict[str, list[int]] = {symbol: [] for symbol in symbols}
    bar_samples: dict[tuple[str, str], list[int]] = {
        (symbol, timeframe): [] for symbol in symbols for timeframe in timeframes
    }

    for symbol in symbols:
        rows = connection.execute(
            """SELECT raw_path,parquet_path,raw_size_bytes FROM historical_tick_days
               WHERE provider_id=? AND symbol=? AND status='COMPLETE'
               ORDER BY session_date DESC LIMIT ?""",
            (provider_id, symbol, SAMPLE_DAYS_PER_DATASET),
        ).fetchall()
        for row in rows:
            raw_path = _safe_archive_file(row["raw_path"])
            parquet_path = _safe_archive_file(row["parquet_path"])
            if raw_path is None or parquet_path is None:
                continue
            try:
                raw_size = raw_path.stat().st_size
                parquet_size = parquet_path.stat().st_size
                manifest_size = int(row["raw_size_bytes"] or 0)
            except OSError:
                continue
            if raw_size <= 0 or parquet_size <= 0 or raw_size != manifest_size:
                continue
            raw_samples[symbol].append(raw_size)
            tick_samples[symbol].append(parquet_size)

        for timeframe in timeframes:
            rows = connection.execute(
                """SELECT parquet_path,parquet_sha256 FROM historical_tick_bar_days
                   WHERE provider_id=? AND symbol=? AND timeframe=? AND status='COMPLETE'
                   ORDER BY session_date DESC LIMIT ?""",
                (provider_id, symbol, timeframe, SAMPLE_DAYS_PER_DATASET),
            ).fetchall()
            for row in rows:
                bar_path = _safe_archive_file(row["parquet_path"])
                if bar_path is None:
                    continue
                try:
                    size = bar_path.stat().st_size
                except OSError:
                    continue
                if size > 0 and str(row["parquet_sha256"] or ""):
                    bar_samples[(symbol, timeframe)].append(size)

    return raw_samples, tick_samples, bar_samples


def _average(values: list[int]) -> int | None:
    return int(round(sum(values) / len(values))) if values else None


def build_archive_readiness_plan(
    *, symbols: list[str] | tuple[str, ...] = DEFAULT_SYMBOLS,
    timeframes: list[str] | tuple[str, ...] = DEFAULT_TIMEFRAMES,
    start_date: date,
    end_date: date,
    provider_id: str = PROVIDER_ID,
) -> dict[str, Any]:
    """Build a zero-network acquisition/coverage plan and sample-based storage estimate."""
    selected_symbols = _normalise_symbols(list(symbols))
    selected_timeframes = _normalise_timeframes(list(timeframes))
    _validate_scope(start_date, end_date, provider_id)
    chunks = split_audit_range(start_date, end_date)
    weekdays = _weekday_count(start_date, end_date)
    calendar_days = (end_date - start_date).days + 1
    root = _data_root()

    connection = _read_only_connection()
    try:
        symbol_marks = ",".join("?" for _ in selected_symbols)
        timeframe_marks = ",".join("?" for _ in selected_timeframes)
        tick_rows = connection.execute(
            f"""SELECT symbol,status,COUNT(*) AS n FROM historical_tick_days
                WHERE provider_id=? AND symbol IN ({symbol_marks})
                  AND session_date>=? AND session_date<=?
                GROUP BY symbol,status""",
            [provider_id, *selected_symbols, start_date.isoformat(), end_date.isoformat()],
        ).fetchall()
        bar_rows = connection.execute(
            f"""SELECT symbol,timeframe,status,COUNT(*) AS n,
                       SUM(CASE WHEN status='COMPLETE' THEN bar_count ELSE 0 END) AS bars
                FROM historical_tick_bar_days
                WHERE provider_id=? AND symbol IN ({symbol_marks})
                  AND timeframe IN ({timeframe_marks})
                  AND session_date>=? AND session_date<=?
                GROUP BY symbol,timeframe,status""",
            [provider_id, *selected_symbols, *selected_timeframes,
             start_date.isoformat(), end_date.isoformat()],
        ).fetchall()
        raw_samples, tick_samples, bar_samples = _complete_samples(
            connection, provider_id=provider_id, symbols=selected_symbols,
            timeframes=selected_timeframes,
        )
    except sqlite3.Error as exc:
        raise RuntimeError("Could not read historical archive manifests in read-only mode.") from exc
    finally:
        connection.close()

    tick_lookup: dict[tuple[str, str], int] = {
        (str(row["symbol"]), str(row["status"])): int(row["n"] or 0) for row in tick_rows
    }
    bar_lookup: dict[tuple[str, str, str], dict] = {
        (str(row["symbol"]), str(row["timeframe"]), str(row["status"])): {
            "days": int(row["n"] or 0), "bars": int(row["bars"] or 0),
        }
        for row in bar_rows
    }

    datasets: list[dict[str, Any]] = []
    complete_estimate = True
    estimated_total = 0
    for symbol in selected_symbols:
        raw_avg = _average(raw_samples[symbol])
        tick_avg = _average(tick_samples[symbol])
        raw_estimate = raw_avg * weekdays if raw_avg is not None else None
        tick_estimate = tick_avg * weekdays if tick_avg is not None else None
        if raw_estimate is None or tick_estimate is None:
            complete_estimate = False
        else:
            estimated_total += raw_estimate + tick_estimate

        timeframe_estimates = []
        tick_complete_days = tick_lookup.get((symbol, "COMPLETE"), 0)
        for timeframe in selected_timeframes:
            samples = bar_samples[(symbol, timeframe)]
            average_bytes = _average(samples)
            projected = average_bytes * weekdays if average_bytes is not None else None
            if projected is None:
                complete_estimate = False
            else:
                estimated_total += projected
            timeframe_estimates.append({
                "timeframe": timeframe,
                "complete_manifest_days_in_range": bar_lookup.get((symbol, timeframe, "COMPLETE"), {}).get("days", 0),
                "failed_manifest_days_in_range": bar_lookup.get((symbol, timeframe, "FAILED"), {}).get("days", 0),
                "complete_bars_in_range": bar_lookup.get((symbol, timeframe, "COMPLETE"), {}).get("bars", 0),
                "sample_days_for_size_estimate": len(samples),
                "average_parquet_bytes_per_complete_day": average_bytes,
                "estimated_parquet_bytes_for_weekday_count": projected,
            })

        datasets.append({
            "symbol": symbol,
            "tick_days_in_range": {
                status: tick_lookup.get((symbol, status), 0)
                for status in ("COMPLETE", "NO_DATA", "NO_TICKS", "FAILED", "DOWNLOADING", "RAW_DOWNLOADED")
            },
            "complete_tick_days_in_range": tick_complete_days,
            "raw_sample_days": len(raw_samples[symbol]),
            "normalized_tick_sample_days": len(tick_samples[symbol]),
            "average_raw_bytes_per_complete_day": raw_avg,
            "average_normalized_parquet_bytes_per_complete_day": tick_avg,
            "estimated_raw_bytes_for_weekday_count": raw_estimate,
            "estimated_normalized_parquet_bytes_for_weekday_count": tick_estimate,
            "timeframes": timeframe_estimates,
        })

    try:
        disk_root = root if root.exists() else root.parent
        free_bytes = int(shutil.disk_usage(disk_root).free)
    except OSError:
        free_bytes = None

    estimate_bytes = estimated_total if complete_estimate else None
    return {
        "schema_version": 1,
        "provider_id": provider_id,
        "symbols": selected_symbols,
        "timeframes": selected_timeframes,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "calendar_days": calendar_days,
        "weekday_count_estimate": weekdays,
        "provider_session_calendar": "WEEKDAYS_ONLY_APPROXIMATION; provider holidays and missing objects are not modeled",
        "audit_chunks": [
            {"start_date": left.isoformat(), "end_date": right.isoformat(),
             "calendar_days": (right - left).days + 1}
            for left, right in chunks
        ],
        "task_counts": {
            "maximum_daily_source_objects_if_every_weekday_exists": len(selected_symbols) * weekdays,
            "download_chunks_per_symbol": len(chunks),
            "maximum_download_chunks": len(selected_symbols) * len(chunks),
            "bar_build_chunks_per_symbol_timeframe": len(chunks),
            "maximum_bar_build_chunks": len(selected_symbols) * len(selected_timeframes) * len(chunks),
        },
        "existing_coverage": {
            "complete_tick_days_in_range": sum(item["complete_tick_days_in_range"] for item in datasets),
            "complete_bar_manifest_days_in_range": sum(
                timeframe["complete_manifest_days_in_range"]
                for item in datasets for timeframe in item["timeframes"]
            ),
            "complete_bar_rows_in_range": sum(
                timeframe["complete_bars_in_range"]
                for item in datasets for timeframe in item["timeframes"]
            ),
        },
        "storage_preflight": {
            "data_directory": str(root),
            "free_bytes_on_data_volume": free_bytes,
            "sampled_estimated_total_bytes": estimate_bytes,
            "estimate_complete_for_every_selected_pair_and_timeframe": complete_estimate,
            "estimated_bytes_include": ["raw_BI5", "normalized_tick_Parquet", "selected_timeframe_Parquet"],
            "estimated_bytes_exclude": ["SQLite_and_WAL_growth", "temporary_files", "news_archives", "PIT_replay_ledgers", "filesystem_overhead"],
            "estimates_by_symbol": datasets,
            "interpretation": (
                "This is an extrapolation from up to 90 recent on-disk completed samples per dataset. "
                "It is not a provider guarantee, exact billing estimate or safe-to-download approval. "
                "An unknown estimate must remain unknown; do not infer a zero-byte requirement."
            ),
        },
        "download_configuration": {
            "provider_download_enabled_in_local_config": bool(config.DUKASCOPY_S3_ENABLED),
            "data_terms_confirmation_flag_set_in_local_config": bool(config.DUKASCOPY_DATA_TERMS_CONFIRMED),
            "explicit_cli_acknowledgements_still_required": True,
            "provider_credentials_checked": False,
            "download_started": False,
        },
        "safety": {
            "network_requests": 0,
            "database_writes": 0,
            "archive_writes": 0,
            "paper_orders_created": 0,
            "broker_orders_sent": 0,
            "live_trading_enabled": False,
        },
        "datasets": datasets,
        "next_step": (
            "Review the sample-based storage estimate and provider terms. Actual acquisition is a separate explicit "
            "run of scripts/run-forex-data-pipeline.py with its existing acknowledgements and local configuration gates."
        ),
    }


def audit_archive_readiness_range(
    *, symbols: list[str] | tuple[str, ...] = DEFAULT_SYMBOLS,
    timeframes: list[str] | tuple[str, ...] = DEFAULT_TIMEFRAMES,
    start_date: date,
    end_date: date,
    provider_id: str = PROVIDER_ID,
    verify_checksums: bool = True,
    max_findings: int = 500,
    on_chunk: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run existing read-only quality audits over a long range, one 31-day chunk at a time."""
    selected_symbols = _normalise_symbols(list(symbols))
    selected_timeframes = _normalise_timeframes(list(timeframes))
    _validate_scope(start_date, end_date, provider_id)
    try:
        max_findings = int(max_findings)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("max_findings must be an integer between 0 and 5000.") from exc
    if not 0 <= max_findings <= 5000:
        raise ValueError("max_findings must be an integer between 0 and 5000.")

    plan = build_archive_readiness_plan(
        symbols=selected_symbols, timeframes=selected_timeframes,
        start_date=start_date, end_date=end_date, provider_id=provider_id,
    )
    chunks = split_audit_range(start_date, end_date)
    tick_statuses: Counter[str] = Counter()
    bar_statuses: Counter[str] = Counter()
    error_codes: Counter[str] = Counter()
    warning_codes: Counter[str] = Counter()
    findings: list[dict[str, Any]] = []
    per_symbol: dict[str, dict[str, Any]] = {
        symbol: {
            "expected_weekday_sessions_estimate": _weekday_count(start_date, end_date),
            "tick_statuses": Counter(),
            "timeframes": {
                timeframe: {"bar_statuses": Counter(), "bar_count": 0, "tick_count": 0,
                          "integrity_errors": 0, "warnings": 0}
                for timeframe in selected_timeframes
            },
            "integrity_errors": 0,
            "warnings": 0,
        }
        for symbol in selected_symbols
    }
    aggregate = {
        "calendar_days": (end_date - start_date).days + 1,
        "weekday_dates_estimate": _weekday_count(start_date, end_date),
        "complete_tick_manifests": 0,
        "complete_bar_manifests": 0,
        "tick_count": 0,
        "valid_tick_count": 0,
        "invalid_tick_count": 0,
        "bar_count": 0,
        "bar_tick_count": 0,
        "integrity_errors": 0,
        "warnings": 0,
    }

    for index, (chunk_start, chunk_end) in enumerate(chunks, start=1):
        result = audit_historical_tick_archive(
            symbols=selected_symbols,
            start_date=chunk_start,
            end_date=chunk_end,
            timeframes=selected_timeframes,
            provider_id=provider_id,
            verify_checksums=verify_checksums,
        )
        chunk_summary = result["summary"]
        for key in (
            "complete_tick_manifests", "complete_bar_manifests", "tick_count",
            "valid_tick_count", "invalid_tick_count", "bar_count", "bar_tick_count",
            "integrity_errors", "warnings",
        ):
            aggregate[key] += int(chunk_summary.get(key) or 0)
        tick_statuses.update(chunk_summary.get("tick_days") or {})
        bar_statuses.update(chunk_summary.get("bar_days") or {})

        for item in result.get("items", []):
            symbol = item["symbol"]
            target = per_symbol[symbol]
            tick_state = str(item.get("tick_status") or "UNKNOWN")
            target["tick_statuses"][tick_state] += 1
            for issue in item.get("errors", []):
                code = str(issue.get("code") or "UNKNOWN")
                error_codes[code] += 1
                target["integrity_errors"] += 1
                if len(findings) < max_findings:
                    findings.append({"symbol": symbol, "session_date": item.get("session_date"),
                                     "timeframe": None, "severity": "ERROR", **issue})
            for warning in item.get("warnings", []):
                code = str(warning.get("code") or "UNKNOWN")
                warning_codes[code] += 1
                target["warnings"] += 1
                if len(findings) < max_findings:
                    findings.append({"symbol": symbol, "session_date": item.get("session_date"),
                                     "timeframe": None, "severity": "WARNING", **warning})
            for bar in item.get("bars", []):
                timeframe = str(bar["timeframe"])
                bar_target = target["timeframes"][timeframe]
                state = str(bar.get("status") or "UNKNOWN")
                bar_target["bar_statuses"][state] += 1
                if state == "COMPLETE" and bar.get("metrics"):
                    bar_target["bar_count"] += int(bar["metrics"].get("bar_count") or 0)
                    bar_target["tick_count"] += int(bar["metrics"].get("tick_count") or 0)
                for issue in bar.get("errors", []):
                    code = str(issue.get("code") or "UNKNOWN")
                    error_codes[code] += 1
                    bar_target["integrity_errors"] += 1
                    target["integrity_errors"] += 1
                    if len(findings) < max_findings:
                        findings.append({"symbol": symbol, "session_date": item.get("session_date"),
                                         "timeframe": timeframe, "severity": "ERROR", **issue})
                for warning in bar.get("warnings", []):
                    code = str(warning.get("code") or "UNKNOWN")
                    warning_codes[code] += 1
                    bar_target["warnings"] += 1
                    target["warnings"] += 1
                    if len(findings) < max_findings:
                        findings.append({"symbol": symbol, "session_date": item.get("session_date"),
                                         "timeframe": timeframe, "severity": "WARNING", **warning})

        if on_chunk:
            on_chunk({
                "chunk": index, "chunks_total": len(chunks),
                "start_date": chunk_start.isoformat(), "end_date": chunk_end.isoformat(),
                "chunk_status": result.get("overall_status"),
                "integrity_errors_so_far": aggregate["integrity_errors"],
                "warnings_so_far": aggregate["warnings"],
            })

    if aggregate["integrity_errors"]:
        status = "BLOCKED"
    elif aggregate["complete_tick_manifests"] == 0:
        status = "NO_ARCHIVE_DATA"
    elif aggregate["warnings"]:
        status = "READY_WITH_WARNINGS"
    else:
        status = "READY"

    matrix = []
    for symbol in selected_symbols:
        item = per_symbol[symbol]
        weekdays = int(item["expected_weekday_sessions_estimate"])
        complete_ticks = int(item["tick_statuses"].get("COMPLETE", 0))
        matrix.append({
            "symbol": symbol,
            "expected_weekday_sessions_estimate": weekdays,
            "complete_tick_days": complete_ticks,
            "weekday_manifest_coverage_pct": round(100 * complete_ticks / weekdays, 2) if weekdays else None,
            "tick_statuses": dict(sorted(item["tick_statuses"].items())),
            "integrity_errors": item["integrity_errors"],
            "warnings": item["warnings"],
            "timeframes": [
                {
                    "timeframe": timeframe,
                    "bar_statuses": dict(sorted(values["bar_statuses"].items())),
                    "complete_bar_count": values["bar_count"],
                    "ticks_represented": values["tick_count"],
                    "integrity_errors": values["integrity_errors"],
                    "warnings": values["warnings"],
                }
                for timeframe, values in item["timeframes"].items()
            ],
        })

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "provider_id": provider_id,
        "symbols": selected_symbols,
        "timeframes": selected_timeframes,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "verify_checksums": bool(verify_checksums),
        "status": status,
        "research_ready": status == "READY",
        "summary": {
            **aggregate,
            "tick_statuses": dict(sorted(tick_statuses.items())),
            "bar_statuses": dict(sorted(bar_statuses.items())),
            "error_codes": dict(sorted(error_codes.items())),
            "warning_codes": dict(sorted(warning_codes.items())),
            "findings_returned": len(findings),
            "findings_omitted_due_to_limit": max(0, sum(error_codes.values()) + sum(warning_codes.values()) - len(findings)),
            "audit_chunks_completed": len(chunks),
        },
        "coverage_matrix": matrix,
        "findings": findings,
        "storage_preflight": plan["storage_preflight"],
        "interpretation": [
            "Weekday session counts are estimates; this audit does not use an authoritative provider holiday calendar.",
            "A missing weekday manifest is a coverage warning, not proof that the provider had an object for that date.",
            "NO_DATA and NO_TICKS are not silently treated as successful sessions.",
            "READY means the selected stored files and manifests passed implemented integrity checks with no warnings; it does not prove continuous market coverage, legal data rights, strategy profitability or live-trading readiness.",
            "The audit is provider-scoped and never blends independent OTC quote feeds.",
        ],
        "safety": {
            "network_requests": 0,
            "database_writes": 0,
            "archive_writes": 0,
            "paper_orders_created": 0,
            "broker_orders_sent": 0,
            "live_trading_enabled": False,
        },
    }


def save_archive_readiness_report(report: dict[str, Any]) -> str:
    """Atomically save an explicit audit report outside the market archive partitions."""
    root = _data_root()
    target_dir = root / "archive_readiness"
    target_dir.mkdir(parents=True, exist_ok=True)
    report_id = str(uuid4())
    target = target_dir / f"{report_id}.json"
    temporary = target.with_suffix(".json.part")
    try:
        temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temporary, target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return str(target)
