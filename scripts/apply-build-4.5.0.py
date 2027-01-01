from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def patch_once(relative: str, old: str, new: str, *, expected: int = 1) -> None:
    path = ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f"Required Nexora file is missing: {relative}")
    content = path.read_text(encoding="utf-8")
    # Check the complete replacement first: many patch anchors are prefixes
    # of their replacement and would otherwise be applied again on rerun.
    if new in content:
        return
    found = content.count(old)
    if found == 0:
        raise RuntimeError(f"Patch anchor not found in {relative}: {old!r}")
    if found != expected:
        raise RuntimeError(f"Expected {expected} patch anchor(s) in {relative}, found {found}")
    path.write_text(content.replace(old, new), encoding="utf-8", newline="\n")


def append_once(relative: str, marker: str, body: str) -> None:
    path = ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f"Required Nexora documentation file is missing: {relative}")
    content = path.read_text(encoding="utf-8")
    if marker in content:
        return
    path.write_text(content.rstrip() + "\n\n" + body.strip() + "\n", encoding="utf-8", newline="\n")


def validate_overlay() -> None:
    required = [
        "apps/api/app/services/data_quality.py",
        "scripts/audit-forex-data-quality.py",
        "tests/test_data_quality.py",
        "docs/BUILD_4.5.0_DATA_QUALITY.md",
    ]
    missing = [item for item in required if not (ROOT / item).is_file()]
    if missing:
        raise FileNotFoundError("Extract the complete Build 4.5.0 ZIP first. Missing: " + ", ".join(missing))

    pipeline = ROOT / "apps/api/app/services/data_pipeline.py"
    if not pipeline.is_file():
        raise FileNotFoundError("Build 4.4.0 baseline is required: data_pipeline.py is missing")
    timeframe_source = (ROOT / "apps/api/app/services/tick_bars.py").read_text(encoding="utf-8")
    if '"30m": 1_800_000' not in timeframe_source:
        raise RuntimeError("Build 4.4.0 baseline is required: 30m is not registered in tick_bars.py")


def main() -> int:
    try:
        validate_overlay()

        patch_once(
            "apps/api/app/api/data_operations.py",
            "from ..services.data_operations import (\n    get_data_operations_summary, import_tick_archive_batch_to_pit, plan_tick_download,\n)\n",
            "from ..services.data_operations import (\n    get_data_operations_summary, import_tick_archive_batch_to_pit, plan_tick_download,\n)\n"
            "from ..services.data_quality import audit_historical_tick_archive\n",
        )
        route = '''\n\n@router.get("/quality")\ndef historical_archive_quality(\n    start_date: date,\n    end_date: date,\n    symbols: str = Query(default="EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,USDCHF,NZDUSD"),\n    timeframes: str = Query(default="1m,5m,15m,30m,1h,4h,1d"),\n    provider_id: str = "dukascopy_s3",\n    verify_checksums: bool = True,\n):\n    try:\n        selected_symbols = [item.strip() for item in symbols.split(",") if item.strip()]\n        selected_timeframes = [item.strip() for item in timeframes.split(",") if item.strip()]\n        return audit_historical_tick_archive(\n            symbols=selected_symbols, start_date=start_date, end_date=end_date,\n            timeframes=selected_timeframes, provider_id=provider_id,\n            verify_checksums=verify_checksums,\n        )\n    except ValueError as exc:\n        raise HTTPException(400, str(exc)) from exc\n    except RuntimeError as exc:\n        raise HTTPException(503, str(exc)) from exc\n'''
        endpoint_marker = '@router.get("/quality")\ndef historical_archive_quality('
        append_once("apps/api/app/api/data_operations.py", endpoint_marker, route)

        patch_once("apps/api/app/main.py", '"4.4.0"', '"4.5.0"', expected=2)
        patch_once("pyproject.toml", 'version = "4.3.0"', 'version = "4.5.0"')
        patch_once(
            "README.md",
            "**Release:** Build 4.4.0 — Resumable Historical Data Pipeline",
            "**Release:** Build 4.5.0 — Historical Data Quality Gate",
        )
        patch_once(
            "docs/FILE_AND_FUNCTION_INVENTORY.md",
            "# File and function inventory — cumulative release appendices through Build 4.4.0",
            "# File and function inventory — cumulative release appendices through Build 4.5.0",
        )

        inventory_appendix = """
<!-- NEXORA_BUILD_4_5_0_DATA_QUALITY_INVENTORY -->
## Build 4.5.0 — Historical data quality gate

New files:
- `apps/api/app/services/data_quality.py` — read-only daily tick and tick-bar integrity audit using SQLite mode=ro; safe path containment; optional SHA-256 checks; Parquet schema, row-count, metadata, UTC bucket, quote OHLC and manifest reconciliation; orphaned bars and weekend/missing/NO_DATA/NO_TICKS/FAILED distinction. Named definitions: `_normalise_symbols`, `_normalise_timeframes`, `_safe_data_path`, `_day_start_ms`, `_missing_day_kind`, `_error`, `_valid_sha256`, `_inspect_tick_parquet`, `_inspect_bar_parquet`, `audit_historical_tick_archive` (10).
- `scripts/audit-forex-data-quality.py` — bounded command-line audit for selected pairs, dates and timeframes; checksums enabled by default. Named definitions: `parse_date`, `build_parser`, `main` (3).
- `scripts/apply-build-4.5.0.py` — idempotent overlay checks and route/version/document patching. Named definitions: `patch_once`, `append_once`, `validate_overlay`, `main` (4).
- `tests/test_data_quality.py` — scope validation, weekday/weekend classification, failed manifests, a complete Parquet+bar audit and checksum mismatch regression tests.
- `docs/BUILD_4.5.0_DATA_QUALITY.md` and `README-BUILD-4.5.0.txt` — usage, semantics and acceptance limitations.

Modified files:
- `apps/api/app/api/data_operations.py` — adds read-only `GET /api/data-ops/quality`.
- `apps/api/app/main.py`, `pyproject.toml`, `README.md`, `docs/IMPLEMENTATION_STATUS.md`, this inventory and the project master TXT — release metadata and implementation records.

No database schema, provider settings, download permissions, strategy behavior, paper automation, broker connection or real execution setting is changed. The audit uses bounded Parquet batches and processes up to 31 calendar days per invocation.
"""
        append_once("docs/FILE_AND_FUNCTION_INVENTORY.md", "NEXORA_BUILD_4_5_0_DATA_QUALITY_INVENTORY", inventory_appendix)

        status_appendix = """
## Build 4.5.0 — Historical data quality gate

- Added a local-only, read-only audit over daily raw BI5 and normalized tick Parquet manifests plus derived quote-side tick-bar Parquet.
- Verifies path containment, file existence, optional-by-flag SHA-256, raw-file size, Parquet schema/row counts, provider/symbol/date/version identity, tick validity counts, UTC timestamp bounds, bar alignment, OHLC consistency, spread validity and manifest checksum links.
- Reports weekend dates separately from missing weekday manifests; preserves distinct `NO_DATA`, `NO_TICKS`, `FAILED`, missing-manifest and corrupt-file states.
- Exposes `GET /api/data-ops/quality` and `scripts/audit-forex-data-quality.py`; checksum verification is on by default and one run is limited to 31 calendar days.
- The report's `READY` state is an archive-integrity result for the selected scope, not evidence of continuous market coverage, historical public availability, profitable performance or live readiness.
- No provider request, download, archive/database write, automated repair or broker execution is introduced. Real execution remains hard-disabled.
"""
        append_once("docs/IMPLEMENTATION_STATUS.md", "## Build 4.5.0 — Historical data quality gate", status_appendix)

        master_appendix = """

======================================================================
BUILD 4.5.0 — HISTORICAL DATA QUALITY GATE
======================================================================

PURPOSE
- Add a read-only quality gate for the local historical tick archive and
  derived quote-side timeframe bars created by Build 4.4.0.
- Reconcile daily SQLite manifests with raw BI5 and Parquet files, file
  checksums, schema identity, counts, timestamps, UTC buckets and quote OHLC.
- Keep weekend/no-data/no-ticks/failed/missing/corrupt states distinct.

NEW FILES
- apps/api/app/services/data_quality.py
- apps/api/app/api route: GET /api/data-ops/quality
- scripts/audit-forex-data-quality.py
- scripts/apply-build-4.5.0.py
- tests/test_data_quality.py
- docs/BUILD_4.5.0_DATA_QUALITY.md
- README-BUILD-4.5.0.txt

EXECUTION
- The CLI is read-only and limited to 31 calendar days per run.
- SHA-256 checks are enabled by default; --skip-checksums skips file hashing
  but still checks containment, existence, Parquet schema, values and counts.
- The audit opens the existing SQLite database in read-only mode, streams Parquet using bounded batches and uses no network access.
- Saturday/Sunday missing manifests are EXPECTED_WEEKEND, not failed sessions.
- Missing weekdays are warnings. NO_DATA and NO_TICKS are distinct statuses.
- FAILED manifests or corrupt/mismatched files block archive readiness.

LIMITATIONS
- A READY report is only an integrity result for the selected provider/date/
  symbol/timeframe scope. It does not prove continuous quote coverage, that a
  source was publicly available at the timestamp, or that any strategy is
  profitable or ready for real-money use.
- This build does not download, repair, rewrite or delete historical data.
- No data-provider permissions, AWS credentials, .env settings, paper-worker
  behavior or broker execution settings are changed. Real execution remains
  hard-disabled.

APPLY / VERIFY
  .\\.venv\\Scripts\\python.exe scripts\\apply-build-4.5.0.py
  .\\.venv\\Scripts\\python.exe -m pytest tests\\test_data_quality.py -q
  .\\.venv\\Scripts\\python.exe -m pytest -q
  cd apps\\dashboard; npm run build; cd ..\\..

RUN
  .\\.venv\\Scripts\\python.exe scripts\\audit-forex-data-quality.py --start-date 2024-01-01 --end-date 2024-01-31 --symbols EURUSD --timeframes 1m 5m 15m 30m 1h 4h 1d
"""
        append_once(
            "Everything about project/Everythign about Project.txt",
            "BUILD 4.5.0 — HISTORICAL DATA QUALITY GATE",
            master_appendix,
        )
        append_once(
            "README.md",
            "## Build 4.5.0 — Historical data quality gate",
            """
## Build 4.5.0 — Historical data quality gate

Build 4.5.0 adds a read-only audit of local raw BI5, normalized tick Parquet and derived bid/ask/mid/spread bars. It checks manifests, checksums, file containment, Parquet schema/counts, timestamps, UTC buckets and quote OHLC consistency. Weekend, missing weekday, `NO_DATA`, `NO_TICKS`, `FAILED` and corrupt-file states remain distinct. Run `scripts/audit-forex-data-quality.py` or call `GET /api/data-ops/quality`. Checksums are verified by default; one audit covers up to 31 calendar days. The audit does not download, repair or write archive data. `READY` is not a trading-performance or live-readiness claim.
""",
        )

        print("Applied Nexora Build 4.5.0 successfully.")
        print("Added the read-only historical data quality gate; downloads and real execution remain unchanged.")
        return 0
    except Exception as exc:
        print(f"Build 4.5.0 apply failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
