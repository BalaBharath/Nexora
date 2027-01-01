from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def patch_once(relative: str, old: str, new: str, *, expected: int = 1) -> None:
    path = ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f"Required Nexora file is missing: {relative}")
    content = path.read_text(encoding="utf-8")
    found = content.count(old)
    if found == 0:
        if new in content:
            return  # Idempotent re-apply.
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
        "apps/api/app/services/data_pipeline.py",
        "scripts/run-forex-data-pipeline.py",
        "tests/test_data_pipeline.py",
        "docs/BUILD_4.4.0_DATA_PIPELINE.md",
    ]
    missing = [item for item in required if not (ROOT / item).is_file()]
    if missing:
        raise FileNotFoundError("Extract the complete Build 4.4.0 ZIP first. Missing: " + ", ".join(missing))
    if (ROOT / ".data").exists() is False:
        print("NOTE: .data does not exist yet; the first API startup will initialize the local database.")


def main() -> int:
    try:
        validate_overlay()

        # Canonical stored/replay timeframe registry.
        patch_once(
            "apps/api/app/domain/instruments.py",
            '    "15m": "INTRADAY",\n    "1h": "INTRADAY",',
            '    "15m": "INTRADAY",\n    "30m": "INTRADAY",\n    "1h": "INTRADAY",',
        )
        patch_once(
            "apps/api/app/services/tick_bars.py",
            '    "15m": 900_000,\n    "1h": 3_600_000,',
            '    "15m": 900_000,\n    "30m": 1_800_000,\n    "1h": 3_600_000,',
        )
        patch_once(
            "apps/api/app/api/data_operations.py",
            'pattern=r"^(1m|5m|15m|1h|4h|1d)$"',
            'pattern=r"^(1m|5m|15m|30m|1h|4h|1d)$"',
        )
        patch_once(
            "apps/api/app/api/tick_research.py",
            'Literal["1m", "5m", "15m", "1h", "4h", "1d"]',
            'Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"]',
            expected=2,
        )

        patch_once(
            "Everything about project/Everythign about Project.txt",
            "Version: 3.7.0", "Version: 4.4.0",
        )
        patch_once(
            "Everything about project/Everythign about Project.txt",
            "Created: 30 December 2026", "Created: 1 January 2027",
        )
        patch_once(
            "Everything about project/Everythign about Project.txt",
            'Status: Builds 1.0.0–1.8.0 provide the read-only MT5 quote bridge, polling-based live quote recorder, completed bid/ask bars, manual paper fills, live-market feature/regime/strategy intelligence and seven-pair opportunity ranking. Builds 1.9.0–2.2.0 add local archive/storage accounting, bounded sample-based acquisition planning, batch import of existing tick-derived bars into the point-in-time archive, quote-side cost sensitivity and chronological walk-forward diagnostics. Real broker execution remains hard-disabled.',
            'Status: Builds 3.8.0–4.3.0 are integrated and CI-validated. Build 4.4.0 adds a resumable historical tick-to-timeframe pipeline for all seven Forex pairs, optional PIT mid-OHLC preparation and 30m timeframe support. Dukascopy downloads remain disabled by default and require explicit local rights/cost acknowledgements. Real broker execution remains hard-disabled.',
        )
        patch_once(
            "docs/FILE_AND_FUNCTION_INVENTORY.md",
            "# File and function inventory — builds 2.9.0–3.1.0",
            "# File and function inventory — cumulative release appendices through Build 4.4.0",
        )
        patch_once(
            "docs/FILE_AND_FUNCTION_INVENTORY.md",
            "- Tracked project source files (excluding runtime data/caches): **124** (122 project files + this inventory + the master TXT).\n- Python named function/method definitions: **203** (142 application, 48 tests/fixtures, 13 updater/tooling).\n- TypeScript/TSX named function/component definitions: **32**.\n- Total named function/method definitions: **235**.",
            "The original global totals below were measured at the Build 2.9.0–3.1.0 baseline and are historical. Per-build appendices record each later addition and its named definitions; do not treat the old totals as current.",
        )

        # Release metadata is descriptive only; it does not change execution settings.
        patch_once(
            "apps/api/app/main.py",
            '"4.3.0"', '"4.4.0"', expected=2,
        )
        patch_once(
            "README.md",
            '**Release:** Combined Builds 3.8.0–4.3.0 — Strategy Council and Paper Automation Validation',
            '**Release:** Build 4.4.0 — Resumable Historical Data Pipeline',
        )

        inventory_appendix = """
<!-- NEXORA_BUILD_4_4_0_DATA_PIPELINE_INVENTORY -->
## Build 4.4.0 — Resumable historical data pipeline

New files:
- `apps/api/app/services/data_pipeline.py` — zero-network planning, bounded date chunking, safe PIT chunk sizing, storage preflight, serial orchestration of existing Dukascopy ingestion/tick-bar/PIT services, atomic per-run JSON reports. Named definitions: `_normalise_symbols`, `_normalise_timeframes`, `split_date_range`, `pit_chunk_days`, `_weekday_count`, `_storage_preflight`, `build_data_pipeline_plan`, `_write_run_report`, `run_data_pipeline`, nested `checkpoint` (10).
- `scripts/run-forex-data-pipeline.py` — all-pair defaults, historical date-range plan, explicit execute/download/PIT flags and progress output. Named definitions: `parse_date`, `build_parser`, `main` (3).
- `scripts/apply-build-4.4.0.py` — idempotent overlay validation and source/document patching. Named definitions: `patch_once`, `append_once`, `validate_overlay`, `main` (4).
- `tests/test_data_pipeline.py` — date-chunk, PIT safety-cap, plan, acknowledgement, local-run and orchestration tests. Named test definitions: 12.
- `docs/BUILD_4.4.0_DATA_PIPELINE.md` — design, run commands, provider rights, storage and acceptance limitations.
- `README-BUILD-4.4.0.txt` — concise apply/run quick-start.

Modified files:
- `apps/api/app/domain/instruments.py` — adds the canonical 30m intraday timeframe.
- `apps/api/app/services/tick_bars.py` — adds UTC 30m tick-bar aggregation.
- `apps/api/app/api/data_operations.py` — allows 30m PIT import requests.
- `apps/api/app/api/tick_research.py` — exposes 30m in tick research endpoints/backtest schema.
- `apps/api/app/main.py` — release version 4.4.0.
- `README.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/FILE_AND_FUNCTION_INVENTORY.md`, and this master TXT — Build 4.4.0 documentation.

The pipeline composes existing services rather than reimplementing the downloader/normalizer. The all-range command chunks work at 31 days or fewer; 1m PIT import is further divided into six-day batches to stay below the existing 10,000-bar-per-pair ceiling. New runtime manifests are written under `.data/pipeline_runs/` and are excluded from Git/ZIPs.

Limitations retained: Dukascopy remains AWS S3 Requester Pays and disabled unless both local gates and CLI acknowledgements are supplied; every download requires an explicit local-storage-risk acknowledgement and is blocked when the sampled raw+Parquet estimate reaches 95% of free disk space; missing weekend/holiday objects are reported rather than fabricated. Optional PIT preparation imports mid-OHLC only with reconstructed source availability, not historical Nexora observation. This milestone does not yet connect Build 4.0 Historical-Paper trade execution to PIT quote-side bars, does not train models, and does not change Live-Paper or Live-Real execution. Real execution remains hard-disabled.
"""
        append_once("docs/FILE_AND_FUNCTION_INVENTORY.md", "NEXORA_BUILD_4_4_0_DATA_PIPELINE_INVENTORY", inventory_appendix)

        append_once(
            "docs/IMPLEMENTATION_STATUS.md",
            "## Build 4.4.0 — Resumable historical data pipeline",
            """
## Build 4.4.0 — Resumable historical data pipeline

- Added a no-network date-range planner and serial execution orchestrator that chunks arbitrary supported historical windows into at most 31-day provider/bar operations.
- Added optional explicit Dukascopy S3 acquisition using the existing Requester Pays/data-rights gates and a mandatory local-storage-risk acknowledgement on every download, with a hard stop if a complete sample estimate is at least 95% of free disk space.
- Added 30m to the stored UTC tick-derived timeframe registry (1m, 5m, 15m, 30m, 1h, 4h, 1d).
- Added optional PIT MID-OHLC preparation in chunks bounded by the existing 10,000-bar-per-pair limit.
- Per-run reports are persisted under `.data/pipeline_runs/`; raw and normalized archive manifests remain the durable daily checkpoints.
- The PIT import remains mid-price only with reconstructed source availability. End-to-end PIT quote-side Historical-Paper execution is still a follow-up; Live-Paper parity and live-readiness are not claimed.
- No new data API key is introduced. Dukascopy remains disabled by default; real execution remains hard-disabled.
""",
        )

        master_appendix = """

======================================================================
BUILD 4.4.0 — RESUMABLE HISTORICAL DATA PIPELINE
======================================================================

Baseline: BalaBharath/Nexora main @ c859a7b97fe7822653f47150754566bc2387be49.

PURPOSE
- Provide one date-range orchestration command for the existing historical
  tick downloader, raw/normalized archive, UTC tick-derived timeframes and
  optional point-in-time mid-OHLC preparation.
- Allow date ranges longer than the individual service's 31-day limit by
  splitting all work into bounded, inclusive, non-overlapping chunks.
- Preserve the existing per-day checksums/manifests as resume checkpoints.
- Add the stored 30m timeframe alongside 1m, 5m, 15m, 1h, 4h and 1d.

NEW FILES
- apps/api/app/services/data_pipeline.py
- scripts/run-forex-data-pipeline.py
- scripts/apply-build-4.4.0.py
- tests/test_data_pipeline.py
- docs/BUILD_4.4.0_DATA_PIPELINE.md
- README-BUILD-4.4.0.txt

EXECUTION
- Plan-only is the default. It makes no provider request and writes no archive.
- --execute builds local tick-derived bars from existing normalized data.
- --execute --download enables the pre-existing Dukascopy acquisition route
  only after two CLI acknowledgements and both local .env gates are present.
- All pairs are processed serially. Work is chunked to 31 calendar days.
- --prepare-pit is optional; the 1m PIT batches are split to six days maximum
  to remain below the 10,000-bar-per-pair limit.
- Each actual run writes a JSON report to .data/pipeline_runs/<run_id>.json.
- Runtime manifests, .data, .env, .venv and node_modules are not in the ZIP.

TIMEFRAME
- Canonical timeframes: 1m, 5m, 15m, 30m, 1h, 4h and 1d.
- UTC alignment is retained. Only valid archived ticks contribute to bars.
- Bid/ask/mid/spread remain separately stored in the quote-side tick-bar
  archive; source quote-volume fields are not global traded volume.

DATA RIGHTS / STORAGE / PROVIDER
- No new market-data API key is introduced. Dukascopy uses the local AWS
  credential chain and the existing Requester Pays bucket.
- AWS charges may apply. The feed-specific data-use rights must be verified;
  a published general Dukascopy terms page is not assumed to be the S3 feed
  licence. Never share AWS credentials or .env in chat or Git.
- Storage estimates use local completed-day samples only. An incomplete
  estimate is informational; every download requires --acknowledge-storage-risk.
  A complete estimate at least 95% of free disk space blocks the download.
  The estimate is not a guarantee of actual disk use.

LIMITS / NEXT REQUIREMENT
- Missing weekend/holiday data is reported as NO_DATA and is not fabricated.
- Optional PIT import contains mid OHLC only. source_available_at is
  reconstructed from bar close plus a configured delay, while observed_at is
  assigned at current import time; it is not historical Nexora observation.
- Build 4.4.0 does NOT yet connect Build 4.0 Historical-Paper's trade
  execution path to strict PIT quote-side data. A later integration must
  guarantee no future price/news/revision leakage and use bid/ask-aware fills.
- No strategy/model training or Live-Paper autonomous changes are made.
  LIVE_TRADING_ENABLED remains hard-disabled.

APPLY / VERIFY
From D:\\Project - S after extracting the ZIP:
  Set-ExecutionPolicy -Scope Process Bypass
  .\\.venv\\Scripts\\python.exe scripts\\apply-build-4.4.0.py
  .\\.venv\\Scripts\\python.exe -m pytest
  cd apps\\dashboard; npm run build; cd ..\\..

Review a one-month plan first; then run a small one-pair history window.
Inspect .data/pipeline_runs/<run_id>.json and Data Hub coverage. Check git
status/diff and never stage .data/.env/dependencies/caches.
"""
        append_once(
            "Everything about project/Everythign about Project.txt",
            "BUILD 4.4.0 — RESUMABLE HISTORICAL DATA PIPELINE",
            master_appendix,
        )

        append_once(
            "README.md",
            "## Build 4.4.0 — Resumable historical data pipeline",
            """
## Build 4.4.0 — Resumable historical data pipeline

The historical data pipeline can plan or execute multi-month/year date ranges in bounded chunks. Plan-only is the default and makes no network requests. Actual Dukascopy S3 downloads require `--execute --download`, both existing local `.env` gates, `--acknowledge-requester-pays`, `--confirm-data-rights`, and storage-risk acknowledgement on every download. See `docs/BUILD_4.4.0_DATA_PIPELINE.md`.

Stored UTC tick-derived timeframes now include 1m, 5m, 15m, 30m, 1h, 4h and 1d. The optional PIT import is mid-OHLC only; this build does not claim end-to-end PIT quote-side Historical-Paper trade execution. Real broker execution remains hard-disabled.
""",
        )

        print("Applied Nexora Build 4.4.0 successfully.")
        print("Added the resumable historical pipeline and 30m timeframe; real execution was not changed.")
        return 0
    except Exception as exc:
        print(f"Build 4.4.0 apply failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
