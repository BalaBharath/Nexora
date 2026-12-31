from __future__ import annotations

import subprocess
import sys
from pathlib import Path

EXPECTED_BASE = "b049334220b2889296cf09a81866c67c59359e37"
MARKER = "NEXORA_BUILDS_1_9_TO_2_2"
ROOT = Path(__file__).resolve().parents[1]


def read_text(relative: str) -> str:
    path = ROOT / relative
    if not path.is_file():
        raise RuntimeError(f"Required project file is missing: {relative}")
    return path.read_text(encoding="utf-8")


def write_text(relative: str, value: str) -> None:
    path = ROOT / relative
    path.write_text(value, encoding="utf-8", newline="\n")


def patch_once(relative: str, anchor: str, replacement: str, label: str) -> None:
    content = read_text(relative)
    if MARKER in content:
        return
    if content.count(anchor) != 1:
        raise RuntimeError(
            f"Cannot safely patch {relative}: expected exactly one anchor for {label}; found {content.count(anchor)}"
        )
    write_text(relative, content.replace(anchor, replacement, 1))


def append_once(relative: str, block: str, marker: str) -> None:
    content = read_text(relative)
    if marker in content:
        return
    separator = "\n" if content.endswith("\n") else "\n\n"
    marker_line = "" if marker in block else (f"<!-- {marker} -->\n" if relative.endswith(".md") else marker + "\n")
    write_text(relative, content + separator + marker_line + block.strip() + "\n")


def git_head() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT,
        text=True, capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("This updater must be run inside the Nexora Git repository.")
    return result.stdout.strip()


def main() -> int:
    current = git_head()
    if current != EXPECTED_BASE:
        raise RuntimeError(
            "Wrong base revision. This package targets " + EXPECTED_BASE +
            "; current HEAD is " + current + ". Update the local main branch and use a package built for that revision."
        )

    required_new_files = [
        "apps/api/app/services/data_operations.py",
        "apps/api/app/services/tick_cost_sensitivity.py",
        "apps/api/app/services/walk_forward.py",
        "apps/api/app/api/data_operations.py",
        "apps/api/app/api/research_validation.py",
        "apps/dashboard/src/DataOperationsPanel.tsx",
        "apps/dashboard/src/ResearchValidationPanel.tsx",
        "tests/test_data_operations.py",
        "tests/test_research_validation.py",
    ]
    for relative in required_new_files:
        if not (ROOT / relative).is_file():
            raise RuntimeError(f"Overlay file was not extracted: {relative}")

    # Extend the existing quote-side backtester so the same selected provider
    # can be audited consistently by normal runs and validation experiments.
    relative = "apps/api/app/services/tick_research.py"
    content = read_text(relative)
    if "provider_id: str = \"dukascopy_s3\"" not in content:
        anchor = "    position_fraction: float = 0.1,\n) -> dict:\n"
        replacement = "    position_fraction: float = 0.1,\n    provider_id: str = \"dukascopy_s3\",\n) -> dict:\n"
        if content.count(anchor) != 1:
            raise RuntimeError("Cannot safely extend tick_research.run_tick_bar_backtest signature.")
        content = content.replace(anchor, replacement, 1)
        read_anchor = "bars = read_tick_bars(symbol, timeframe, start_date, end_date, limit=MAX_BACKTEST_BARS, require_complete=True)"
        read_replacement = "bars = read_tick_bars(symbol, timeframe, start_date, end_date, limit=MAX_BACKTEST_BARS, provider_id=provider_id, require_complete=True)"
        if content.count(read_anchor) != 1:
            raise RuntimeError("Cannot safely bind tick backtest to the selected provider.")
        content = content.replace(read_anchor, read_replacement, 1)
        result_anchor = '        "symbol": symbol,\n        "timeframe": timeframe,\n'
        if content.count(result_anchor) != 1:
            raise RuntimeError("Cannot safely add provider provenance to tick backtest result.")
        content = content.replace(result_anchor, '        "symbol": symbol,\n        "provider_id": provider_id,\n        "timeframe": timeframe,\n', 1)
        config_anchor = '        "symbol": symbol, "timeframe": timeframe, "strategy_id": strategy_id,\n'
        if content.count(config_anchor) != 1:
            raise RuntimeError("Cannot safely add provider provenance to tick backtest configuration.")
        content = content.replace(config_anchor, '        "symbol": symbol, "provider_id": provider_id, "timeframe": timeframe, "strategy_id": strategy_id,\n', 1)
        write_text(relative, content)

    # Register additive API routers and bump the displayed release.
    main_path = "apps/api/app/main.py"
    main_content = read_text(main_path)
    if "from .api.data_operations import router as data_operations_router" not in main_content:
        anchor = "from .api.live_research import router as live_research_router\n"
        replacement = anchor + "from .api.data_operations import router as data_operations_router\nfrom .api.research_validation import router as research_validation_router\n"
        if main_content.count(anchor) != 1:
            raise RuntimeError("Cannot safely register the new API router imports.")
        main_content = main_content.replace(anchor, replacement, 1)
    if "app.include_router(data_operations_router)" not in main_content:
        anchor = "app.include_router(live_research_router)\n"
        replacement = anchor + "app.include_router(data_operations_router)\napp.include_router(research_validation_router)\n"
        if main_content.count(anchor) != 1:
            raise RuntimeError("Cannot safely register the new API routers.")
        main_content = main_content.replace(anchor, replacement, 1)
    main_content = main_content.replace('version="1.8.0"', 'version="2.2.0"', 1)
    main_content = main_content.replace('"release": "1.8.0"', '"release": "2.2.0"', 1)
    write_text(main_path, main_content)

    # Add the new panels to the existing Data Hub. The visual trading cockpit
    # discussed with the user is intentionally deferred and is not implemented.
    data_hub = "apps/dashboard/src/DataHub.tsx"
    hub_content = read_text(data_hub)
    if "import DataOperationsPanel from './DataOperationsPanel'" not in hub_content:
        anchor = "import LiveIntelligencePanel from './LiveIntelligencePanel'\n"
        replacement = anchor + "import DataOperationsPanel from './DataOperationsPanel'\nimport ResearchValidationPanel from './ResearchValidationPanel'\n"
        if hub_content.count(anchor) != 1:
            raise RuntimeError("Cannot safely add the Data Hub panel imports.")
        hub_content = hub_content.replace(anchor, replacement, 1)
    if "<DataOperationsPanel />" not in hub_content:
        anchor = "      <TickResearchPanel />\n"
        replacement = anchor + "      <DataOperationsPanel />\n      <ResearchValidationPanel />\n"
        if hub_content.count(anchor) != 1:
            raise RuntimeError("Cannot safely mount the new Data Hub panels.")
        hub_content = hub_content.replace(anchor, replacement, 1)
    write_text(data_hub, hub_content)

    pyproject = read_text("pyproject.toml")
    if 'version = "2.2.0"' not in pyproject:
        if pyproject.count('version = "1.8.0"') != 1:
            raise RuntimeError("Cannot safely bump pyproject version.")
        pyproject = pyproject.replace('version = "1.8.0"', 'version = "2.2.0"', 1)
        write_text("pyproject.toml", pyproject)

    blocks = {
        "README.md": """## Current release: Builds 1.9.0–2.2.0

This combined release adds local historical archive accounting and dry-run acquisition planning, bounded local tick-bar imports into the point-in-time archive, provider-aware quote-side cost sensitivity, and chronological expanding-window validation. Historical provider downloads remain manual, require the existing data-rights and Requester Pays acknowledgements, and are never triggered by dashboard refreshes. See `README-BUILDS-1.9-2.2-APPLY.txt`.""",
        "apps/api/README.md": """## Builds 1.9.0–2.2.0 API additions

- `GET /api/data-ops/summary`: local disk categories, historical tick coverage, PIT facts and bars; no network calls.
- `GET /api/data-ops/plan`: a bounded, sample-based Dukascopy date/pair acquisition estimate; dry-run only.
- `POST /api/data-ops/import-pit-bars`: imports existing local tick-derived mid bars to the immutable PIT store; no provider download.
- `POST /api/research-validation/cost-sensitivity`: replays the same provider-scoped tick-derived bid/ask bars at 1x/2x/3x commission and slippage assumptions.
- `POST /api/research-validation/walk-forward` and `GET /api/research-validation/walk-forward`: expanding chronological train/validation/OOS diagnostics, persisted in `research_experiments`.

The walk-forward runner does not fit or optimize parameters. Real execution remains disabled.""",
        "docs/ARCHITECTURE.md": """## Builds 1.9.0–2.2.0 data and validation flow

The data-operations service inspects only the local `.data` directory and SQLite manifests. It groups raw BI5 ticks, normalized Parquet, derived tick bars, raw GDELT archives, SQLite files and other data; estimates daily historical archive bytes only from completed local sample days; and emits a bounded weekday-aware acquisition plan. It makes no provider requests.

The batch PIT importer reuses completed local tick-derived bars and writes mid-price bars through the existing immutable point-in-time service. Provider identity and source-availability delay remain explicit. Quote-side research and walk-forward validation continue to use the provider-scoped tick-bar Parquet archive directly, with bid/ask-side fills and no synthetic OHLC fallback.""",
        "docs/IMPLEMENTATION_STATUS.md": """## Builds 1.9.0–2.2.0 status

Implemented in the combined overlay: local storage and archive coverage reporting; sample-based Dukascopy dry-run acquisition plans; batch import of existing local tick-derived mid bars into PIT; provider-aware tick-bar backtest selection; deterministic 1x/2x/3x commission/slippage sensitivity runs; and expanding-window chronological train/validation/out-of-sample research diagnostics persisted in the existing research experiment table.

Not implemented: automatic provider downloads from the dashboard; article full-text crawling; event-by-event per-tick order simulation; order-book/queue, latency distribution, market impact, margin/financing/contract conversion; parameter optimization or machine-learning fitting; visual TradingView-style three-mode cockpit; real broker execution.""",
        "docs/SAFETY_AND_LIMITS.md": """## Builds 1.9.0–2.2.0 safety and limits

- Data operations and dry-run planning make zero network requests. Dukascopy S3 remains Requester Pays and requires the existing explicit local configuration flags plus command-line acknowledgements.
- Storage forecasts are calculated from observed completed local archive samples. Missing-pair daily rates are reported as unavailable rather than invented. Weekday estimates do not account for FX holidays or missing provider objects and do not estimate AWS charges.
- Batch PIT import reads existing local tick-derived bars only, is limited to 31 calendar days and no more than 10,000 possible bars per pair, and writes mid-price bars with reconstructed availability timing. This does not certify exact historical public availability.
- Cost sensitivity uses bid/ask quote sides for spread plus deterministic adverse slippage; commission is an additional assumed cost. It does not model order-book depth, partial fills, latency distributions, liquidity impact or broker financing.
- Walk-forward windows are chronological and independent from flat. Fixed baseline rules are evaluated; no parameter fitting or selection occurs. Results are diagnostics, not evidence of predictive edge or future profitability.
- Real execution remains hard-disabled. No broker order route is added.""",
        "docs/FILE_AND_FUNCTION_INVENTORY.md": """## Builds 1.9.0–2.2.0 inventory appendix

New service modules:
- `apps/api/app/services/data_operations.py`: `_safe_data_path`, `_file_sizes`, `_bytes_at`, `_archive_rows`, `get_data_operations_summary`, `plan_tick_download`, `import_tick_archive_batch_to_pit`.
- `apps/api/app/services/tick_cost_sensitivity.py`: `run_tick_cost_sensitivity`.
- `apps/api/app/services/walk_forward.py`: `_segment_metrics`, `run_walk_forward_validation`, `list_walk_forward_runs`.

New API modules:
- `apps/api/app/api/data_operations.py`: `PitArchiveBatchRequest`, `data_operations_summary`, `historical_download_plan`, `import_local_tick_bars_to_pit`.
- `apps/api/app/api/research_validation.py`: `ValidationRequest`, `WalkForwardRequest`, `cost_sensitivity`, `walk_forward`, `walk_forward_runs`.

New dashboard panels:
- `DataOperationsPanel.tsx`: local storage categories, pair-level archive measurements, dry-run download estimates and local PIT batch import.
- `ResearchValidationPanel.tsx`: tick-bar commission/slippage sensitivity and chronological walk-forward results.

Existing files extended by the updater: `apps/api/app/main.py`, `apps/api/app/services/tick_research.py`, `apps/dashboard/src/DataHub.tsx`, root/API documentation and the master project TXT.

Tests added: `tests/test_data_operations.py`, `tests/test_research_validation.py`.""",
    }
    for relative, block in blocks.items():
        append_once(relative, block, MARKER)

    # Advance visible project version/status headers without replacing the
    # existing long-form handoff history.
    root_readme = read_text("README.md")
    old_release = "**Release:** Build 1.8.0 — Live Forex Research Intelligence"
    new_release = "**Release:** Build 2.2.0 — Historical Data Operations and Research Validation"
    if old_release in root_readme:
        root_readme = root_readme.replace(old_release, new_release, 1)
        write_text("README.md", root_readme)
    elif new_release not in root_readme:
        raise RuntimeError("Cannot safely advance the README release header.")

    implementation_status = read_text("docs/IMPLEMENTATION_STATUS.md")
    old_status_heading = "# Nexora implementation status — Build 1.0.1"
    new_status_heading = "# Nexora implementation status — Build 2.2.0"
    if old_status_heading in implementation_status:
        implementation_status = implementation_status.replace(old_status_heading, new_status_heading, 1)
        write_text("docs/IMPLEMENTATION_STATUS.md", implementation_status)
    elif new_status_heading not in implementation_status:
        raise RuntimeError("Cannot safely advance the implementation-status heading.")

    master_header_path = "Everything about project/Everythign about Project.txt"
    master_header = read_text(master_header_path)
    if "Version: 1.8.0" in master_header[:2000]:
        master_header = master_header.replace("Version: 1.8.0", "Version: 2.2.0", 1)
    elif "Version: 2.2.0" not in master_header[:2000]:
        raise RuntimeError("Cannot safely advance the master TXT version header.")
    old_master_status = (
        "Status: Builds 1.0.0–1.0.1 provide the read-only MT5 quote bridge. Builds 1.1.0–1.3.0 add manual continuous tick polling, completed quote bars and manual paper-only fills. Builds 1.4.0–1.8.0 connect the Live · Paper dashboard to active MT5 readiness, require the active broker source for each new fill/close, and add live completed-bar features, deterministic market-regime labels, research-only strategy candidates and transparent opportunity ranking. Real broker execution remains hard-disabled."
    )
    new_master_status = (
        "Status: Builds 1.0.0–1.8.0 provide the read-only MT5 quote bridge, polling-based live quote recorder, completed bid/ask bars, manual paper fills, live-market feature/regime/strategy intelligence and seven-pair opportunity ranking. Builds 1.9.0–2.2.0 add local archive/storage accounting, bounded sample-based acquisition planning, batch import of existing tick-derived bars into the point-in-time archive, quote-side cost sensitivity and chronological walk-forward diagnostics. Real broker execution remains hard-disabled."
    )
    if old_master_status in master_header:
        master_header = master_header.replace(old_master_status, new_master_status, 1)
    elif new_master_status not in master_header[:2000]:
        raise RuntimeError("Cannot safely advance the master TXT status header.")
    write_text(master_header_path, master_header)

    master_block = """NEXORA PROJECT DISCUSSION — DEFERRED VISUAL WORKSPACE AND STORAGE REQUIREMENTS
===============================================================================
Recorded: 31 December 2026
Status: DISCUSSED AND RECORDED. The three-mode visual cockpit and expanded daily storage-retention controls are deferred. Builds 1.9.0–2.2.0 include only the initial local storage accounting and research-data workflow.

A. VISUAL TRADING WORKSPACE (DEFERRED)
--------------------------------------
After the core research, data validation, backtesting and paper-execution work
is completed, revisit a unified TradingView-style visual workspace shared by
all three modes:
- Live · Real: eventually show broker-confirmed orders, fills, positions and
  account changes; never display a local intention as a confirmed broker fill.
- Live · Paper: show active live quotes and simulated orders/fills.
- Historical · Paper: show historical replay, playback controls and simulated
  decision/order/fill markers.

The shared screen should include candle charts, selected indicators, strategy
signals, agent approvals/rejections and explanations, entry/exit markers,
protective levels, position and order lifecycle, fills, P&L/equity/drawdown,
and timestamped event/audit logs. The interface should remain consistent while
each mode uses its own data and execution backend. Visual parity does not imply
identical paper/real outcomes; latency, spreads, slippage, liquidity, broker
rules and operational failures can differ. This feature is deferred and must
not be silently pulled into the current data/backtesting release.

B. STORAGE AND DAILY DATA-GROWTH REQUIREMENTS (PLANNING ESTIMATES)
------------------------------------------------------------------
Nexora must account for all local data, not only Forex ticks:
- Raw historical BI5 tick files and normalized Parquet ticks.
- Derived tick bars and ordinary OHLC candles.
- Live MT5 polling ticks and their SQLite database/WAL growth.
- Raw GDELT GKG news ZIP archives and extracted point-in-time news facts.
- GDELT DOC metadata, FRED/ALFRED revisions, economic calendar facts.
- Point-in-time bars/facts, replay snapshots/steps, paper/backtest ledgers,
  walk-forward experiment results, caches and temporary files.

Conversation planning estimates for seven active Forex pairs (not measured
production guarantees): historical ticks plus normalized Parquet about
10–25 MB per active Forex weekday; GDELT raw archive plus extracted relevant
facts about 15–42 MB per calendar day; combined market-tick and news archive
about 25–67 MB on an active Forex weekday and 15–42 MB on a weekend. Live MT5
SQLite recorder growth was discussed as a provisional 100–300 MB per active
recording day; this must be measured against the user's actual broker feed and
SQLite schema before using it for capacity commitments. Macro/calendar records
are expected to be relatively small compared with tick/news archives.

These figures are estimates only. The actual rate depends on pair, provider,
market activity, data compression, metadata/index overhead and retention rules.
Future storage management must measure actual bytes by provider, pair, date
and archive type; report per-day averages and projections; include free disk
space and warning thresholds; and provide retention/compaction controls. Never
extrapolate a missing pair's rate as if it had been measured. Do not start
large provider downloads automatically. Dukascopy S3 is Requester Pays and
requires a separate review of current data-use terms and AWS charges.

C. IMPLEMENTATION SEQUENCE
--------------------------
Builds 1.9.0–2.2.0 establish data operations, local PIT preparation, cost
sensitivity and chronological validation. The unified three-mode visual
trading workspace remains a deferred later-stage deliverable, to be discussed
again when the core research and paper workflow is mature.

D. BUILDS 1.9.0–2.2.0 DELIVERED IN THIS UPDATE
---------------------------------------------
Build 1.9.0 adds local storage/coverage reporting for raw BI5, normalized tick
Parquet, derived bars, GDELT archives, SQLite and other .data files. Daily size
rates are measured only from existing completed local archive samples. The
acquisition planner is a bounded dry-run and makes no network request.

Build 2.0.0 adds a bounded batch importer for already-built local tick-derived
mid-price bars into the immutable point-in-time archive. It supports up to
seven active pairs, a 31-calendar-day range and a 10,000-possible-bars-per-pair
safety ceiling. It does not download provider data or add bid/ask columns to
PIT bars; quote-side research continues to use the tick-bar archive.

Build 2.1.0 adds baseline, 2x and 3x commission/adverse-slippage sensitivity
runs using the same provider-scoped tick-derived bid/ask bars and existing
EMA/RSI baseline rules. Spread remains represented by bid/ask-side fills;
commission is additional and slippage remains a deterministic assumption.

Build 2.2.0 adds expanding chronological train/validation/out-of-sample
windows, per-window metrics and a SHA-256 data digest. Each segment starts
flat and is liquidated at its end. No strategy parameters are fitted or
optimized; these are diagnostics, not proof of a profitable edge.

Verification boundary for the delivered overlay: Python syntax compilation,
TSX syntax transpilation and a twice-run idempotent apply-script fixture were
verified in the isolated build workspace. The complete local Nexora pytest
suite, production dashboard build, actual .data archive, MT5 terminal and
provider requests were not run here; the user must run the supplied local
suite and inspect the UI before committing. Real broker execution remains
hard-disabled.
"""
    append_once(
        "Everything about project/Everythign about Project.txt",
        master_block,
        "NEXORA PROJECT DISCUSSION — DEFERRED VISUAL WORKSPACE AND STORAGE REQUIREMENTS",
    )

    # Compile the new and modified backend modules before declaring success.
    compile_paths = [
        "apps/api/app/main.py",
        "apps/api/app/api/data_operations.py",
        "apps/api/app/api/research_validation.py",
        "apps/api/app/services/data_operations.py",
        "apps/api/app/services/tick_research.py",
        "apps/api/app/services/tick_cost_sensitivity.py",
        "apps/api/app/services/walk_forward.py",
    ]
    result = subprocess.run(
        [sys.executable, "-m", "py_compile", *compile_paths],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("Backend syntax validation failed:\n" + result.stdout + result.stderr)

    print("NEXORA BUILDS 1.9.0–2.2.0 APPLIED")
    print("Base revision:", EXPECTED_BASE)
    print("New data operations and validation routers registered.")
    print("Data Hub panels mounted.")
    print("Master project TXT and current implementation docs appended idempotently.")
    print("Python syntax validation: PASSED")
    print("Next: .\\scripts\\run-tests.ps1, inspect the Data Hub, then review git diff/status before commit.")
    print("No provider downloads, S3 requests, credential reads or broker orders were made by this updater.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("APPLY FAILED:", exc, file=sys.stderr)
        raise SystemExit(1)
