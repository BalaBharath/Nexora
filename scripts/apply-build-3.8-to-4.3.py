from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_BASE = "c45fd654bf66b96c39c38fda2a6f57de5cb1df5d"
MARKER = "NEXORA_BUILDS_3_8_TO_4_3"
OVERLAY = ROOT / "overlay"


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, text=True,
                           capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def read_text(relative: str) -> str:
    path = ROOT / relative
    if not path.is_file():
        raise RuntimeError(f"Required project file is missing: {relative}")
    return path.read_text(encoding="utf-8")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one {label} anchor; found {count}. No files were changed.")
    return source.replace(old, new, 1)


def append_once(source: str, marker: str, content: str) -> str:
    if marker in source:
        return source
    return source.rstrip() + "\n\n" + content.strip() + "\n"


def main() -> int:
    if git("branch", "--show-current") != "main":
        raise RuntimeError("Combined Builds 3.8–4.3 must be applied directly on main; no feature branch or PR is used.")
    head = git("rev-parse", "HEAD")
    if head != EXPECTED_BASE:
        raise RuntimeError(
            "Unexpected base revision.\n"
            f"Expected: {EXPECTED_BASE}\nActual:   {head}\n"
            "Fetch the latest main and use the ZIP prepared for that exact base."
        )

    readme_current = read_text("README.md")
    app_current = read_text("apps/dashboard/src/App.tsx")
    main_current = read_text("apps/api/app/main.py")
    if MARKER in readme_current or MARKER in app_current:
        print("Nexora combined Builds 3.8.0–4.3.0 are already applied; no files changed.")
        if OVERLAY.exists():
            shutil.rmtree(OVERLAY)
        return 0

    tracked_changes = git("status", "--porcelain", "--untracked-files=no")
    if tracked_changes:
        raise RuntimeError("Tracked local modifications exist. Commit or safely set them aside before applying.\n" + tracked_changes)
    if not OVERLAY.is_dir():
        raise RuntimeError("Package overlay folder is missing. Extract the complete ZIP into the project root first.")

    required_payloads = [
        "apps/api/app/services/automation_store.py",
        "apps/api/app/services/strategy_council.py",
        "apps/api/app/services/historical_trade_replay.py",
        "apps/api/app/services/paper_automation.py",
        "apps/api/app/services/paper_recovery.py",
        "apps/api/app/services/paper_forward_validation.py",
        "apps/api/app/api/automation_platform.py",
        "apps/dashboard/src/AutomationCenterPanel.tsx",
        "apps/dashboard/src/automation-center.css",
        "tests/test_strategy_council.py",
        "tests/test_automation_store.py",
        "tests/test_historical_trade_replay.py",
        "tests/test_paper_automation.py",
        "tests/test_paper_recovery.py",
        "tests/test_paper_forward_validation.py",
        "docs/NEXORA_3.8_TO_4.3_COMBINED_SPEC.md",
        "docs/BUILD_3.8_TO_4.3_HANDOFF.txt",
    ]
    missing = [path for path in required_payloads if not (OVERLAY / path).is_file()]
    if missing:
        raise RuntimeError("ZIP payload is incomplete: " + ", ".join(missing))

    # Validate every patch anchor and prepare all document contents before writing.
    app = replace_once(
        app_current,
        "import OpportunityJournalPanel from './OpportunityJournalPanel'\n",
        "import OpportunityJournalPanel from './OpportunityJournalPanel'\nimport AutomationCenterPanel from './AutomationCenterPanel'\n",
        "Automation Center import",
    )
    app = replace_once(
        app,
        "type Page = 'Trading Cockpit' | 'Overview'",
        "type Page = 'Automation Center' | 'Trading Cockpit' | 'Overview'",
        "Automation Center page type",
    )
    app = replace_once(
        app,
        "  { page: 'Opportunity Board', description: 'Eligible and rejected candidates', group: 'Intelligence' },\n",
        "  { page: 'Opportunity Board', description: 'Eligible and rejected candidates', group: 'Intelligence' },\n  { page: 'Automation Center', description: 'Strategy council, paper automation, replay and readiness', group: 'Execution' },\n",
        "Automation Center navigation",
    )
    app = replace_once(
        app,
        '''if (page === 'Trading Cockpit') return <><PageHeading eyebrow="BUILD 3.5.0 / UNIFIED WORKSPACE" title="Trading cockpit"''',
        '''if (page === 'Trading Cockpit') return <><PageHeading eyebrow="BUILDS 3.6–3.7 / OPPORTUNITY WORKSPACE" title="Trading cockpit"''',
        "Trading Cockpit release heading",
    )
    app = replace_once(
        app,
        "  const renderPage = () => {\n",
        "  const renderPage = () => {\n    if (page === 'Automation Center') return <><PageHeading eyebrow=\"BUILDS 3.8–4.3 / AUTOMATION PLATFORM\" title=\"Automation Center\" subtitle=\"Explainable strategy council, global paper controls, detailed historical replay, explicitly armed Live-Paper automation and evidence reporting.\" /><AutomationCenterPanel mode={mode} /></>\n",
        "Automation Center render route",
    )
    app = app.replace(
        "import AutomationCenterPanel from './AutomationCenterPanel'\n",
        f"/* {MARKER} */\nimport AutomationCenterPanel from './AutomationCenterPanel'\n",
        1,
    )

    main = replace_once(
        main_current,
        "from .api.opportunity_journal import router as opportunity_journal_router\n",
        "from .api.opportunity_journal import router as opportunity_journal_router\nfrom .api.automation_platform import router as automation_platform_router\n",
        "automation API import",
    )
    main = replace_once(
        main,
        "    ensure_circuit_schema()\n",
        "    ensure_circuit_schema()\n    from .services.automation_store import ensure_automation_schema\n    ensure_automation_schema()\n",
        "automation schema startup",
    )
    main = replace_once(
        main,
        "        from .services.live_market_data import live_market_service\n        live_market_service.disconnect()\n",
        "        from .services.paper_automation import paper_automation_worker\n        paper_automation_worker.stop(disable=False, acknowledge_pause=False)\n        from .services.paper_protection_monitor import paper_protection_monitor\n        paper_protection_monitor.stop()\n        from .services.live_market_data import live_market_service\n        live_market_service.disconnect()\n",
        "automation shutdown cleanup",
    )
    main = replace_once(main, 'version="3.7.0"', 'version="4.3.0"', "FastAPI version")
    main = replace_once(main, '"release": "3.7.0"', '"release": "4.3.0"', "root release version")
    main = replace_once(
        main,
        "app.include_router(opportunity_journal_router)\n",
        "app.include_router(opportunity_journal_router)\napp.include_router(automation_platform_router)\n",
        "automation router registration",
    )

    readme = replace_once(
        readme_current,
        "**Release:** Build 3.6.0 — Seven-Pair Opportunity Monitor and Multi-Timeframe Workstation",
        "**Release:** Combined Builds 3.8.0–4.3.0 — Strategy Council and Paper Automation Validation",
        "README release line",
    )
    readme = append_once(readme, MARKER, """## Combined Builds 3.8.0–4.3.0 — strategy council, paper automation and validation

This combined release adds a deterministic specialist-rule council with inspectable votes; persistent global paper automation controls; detailed per-trade historical replay over already stored local OHLC bars; an explicitly armed single-process Live-Paper worker using existing quote-side simulated fills and local protection records; fail-closed worker/recovery checks; and a persistent paper-forward evidence report. Historical P&L remains per-pair quote-currency units. The forward assessment is an equal-weight normalized diagnostic, not account equity or a live-readiness certificate.

Automated paper entries are OFF by default and require the existing realized daily-loss/drawdown circuit breaker to be configured/enabled. The worker is process-local and never restores on startup. Real broker account reads and real order routes remain absent; `LIVE_TRADING_ENABLED` remains hard-disabled. Historical replay uses bars already present in `.data`; this release does not download history or use synthetic demo data as evidence.""")

    api_readme = read_text("apps/api/README.md")
    api_readme = append_once(api_readme, MARKER, """## Combined Builds 3.8.0–4.3.0 automation APIs

- `GET /api/automation/council/snapshot`: explainable deterministic specialist votes and risk-review candidates.
- `GET/POST /api/automation/control`: read/update persistent global paper automation controls (OFF by default).
- `POST /api/automation/worker/start` and `/stop`: separately arm/stop the process-local Live-Paper new-entry worker.
- `GET /api/automation/events`, `/attempts`, `/recovery/check`: audit, idempotent attempt history and read-only consistency checks.
- `GET /api/automation/historical-coverage`: read-only per-pair/timeframe/date-range count and readiness for existing local bars.
- `POST /api/automation/historical-replays`, `GET /api/automation/historical-replays`: saved per-trade historical replay from local OHLC archives.
- `POST /api/automation/forward-assessment`, `GET /api/automation/forward-assessment/latest`: paper-forward evidence reports.

The worker uses existing simulated paper endpoints, active-broker fresh quote sizing, the existing portfolio/risk/circuit-breaker gates and the local protection ledger. It does not submit broker orders or read an account. No historical provider download is performed.""")

    implementation = read_text("docs/IMPLEMENTATION_STATUS.md")
    implementation = append_once(implementation, MARKER, """## Combined Builds 3.8.0–4.3.0

Implemented in this combined package:
- Deterministic, explainable specialist council for live-research candidates (data, regime, trend, momentum, spread; news abstains when no adapter is connected).
- Persistent global automation policy, explicitly enabled/armed single-process Live-Paper worker, source+candidate idempotency, risk preflight, capped sizing and local protective-level attachment. Existing protected positions are checked/re-armed with matching monitor assumptions before automation starts after an API restart.
- Per-trade historical replay, per-pair quote-currency equity/drawdown curves, next-bar-open entries, stop-first OHLC exits and stored replay runs from local OHLC archives. A read-only coverage endpoint checks each selected pair/date/timeframe before replay.
- Fail-closed worker status, append-only audit events and read-only paper-ledger/protection reconciliation.
- Persisted paper-forward normalized-return evidence with sample-size and active-day gates.

Important limits: no trained neural/LLM agents; no historical downloads; no consolidated Forex order book; no autonomous startup; worker/monitor coordination is one process only; historical prices may not be bid/ask executable prices; unlike quote currencies are not aggregated into USD; forward reports do not approve real trading. `LIVE_TRADING_ENABLED` remains false.""")

    safety = read_text("docs/SAFETY_AND_LIMITS.md")
    safety = replace_once(safety, "# Safety, scope and limitations — Build 3.6.0", "# Safety, scope and limitations — Combined Builds 3.8.0–4.3.0", "safety document version")
    safety = append_once(safety, MARKER, """## Combined Builds 3.8.0–4.3.0 boundaries

- Specialist council rules are deterministic and explainable. A council result is only qualified for the separate portfolio risk review; it is not a probability or an order.
- New automated paper entries are disabled by default, never auto-start after API restart, and require an explicit enable + arm action. Disabling the global policy signals the worker to stop; stopping new entries leaves the protection monitor running. The worker remains bound to the exact broker/provider source used when it was armed.
- Automated entries use the existing simulated paper ledger only, the exact MT5 broker/provider source active at arm time, current quote-side risk sizing, existing portfolio/circuit-breaker gates and local simulated protection records. A source switch/disconnect fail-closes the new-entry worker.
- The existing protection monitor is polling/process-local, not broker-side protection or a guaranteed fill. It is separate from the new-entry worker; re-arming the paper worker after API restart re-arms protection for compatible existing protected positions, but does not auto-start on application launch.
- The new-entry worker and monitor are not coordinated across multiple API processes. Use one local API process.
- Historical replay consumes the existing local OHLC archive only. The coverage endpoint checks available valid bars and reports whether at least 60 exist for each requested pair/range. It does not fetch new data. Entries use next-bar open; OHLC exits assume stop-first when both levels touch. P&L is per-pair quote-currency units, not aggregated USD.
- Paper-forward metrics use equal-weight normalized per-trade returns. They are not a broker account equity curve or real-trading readiness certificate.
- Reconciliation is read-only and does not auto-repair orders/positions.
- No credential/account read, real broker order endpoint, paid API, cloud service or automatic market-data download is introduced. `LIVE_TRADING_ENABLED` remains hard-disabled.""")

    product_spec = read_text("docs/PRODUCT_WORKSPACE_SPEC.md")
    product_spec = append_once(product_spec, MARKER, """## Combined Builds 3.8.0–4.3.0 implementation and evidence boundary

The Strategy Council is a set of deterministic specialist checks (data readiness, regime compatibility, EMA alignment, momentum and current broker spread). Missing live news/event integration is shown as ABSTAINED, never as a positive vote. Council outputs qualify for risk review only.

Global automation controls persist with `enabled=false` by default. Starting the one-process Live-Paper worker is a separate operator action. The worker checks the active provider/broker, council output, strength/spread limits, per-pair and portfolio position limits, daily automated-trade count, configured realized USD loss/drawdown circuit breaker, current USD-converted position sizing and the existing simulated entry service. It attaches local SL/TP protection and verifies the existing paper protection monitor assumptions; after an API restart, existing protected positions are re-armed only when the operator explicitly arms the worker and source/cost assumptions match. Disabling the global policy stops new entries. No order route exists outside Live-Paper simulation.

Historical replay reads only local OHLC rows already stored by Nexora. A read-only coverage endpoint reports valid bar counts/date ranges for each selected pair and timeframe, and the UI requires at least 60 valid bars per pair before replay. It records trade-level entries/exits and per-pair quote-currency equity/drawdown curves. The price basis may be midpoint/CSV/archive OHLC rather than executable bid/ask. It does not download Dukascopy or any other history.

Paper-forward validation uses closed simulated positions, return on each trade's entry notional, equal-weight normalized compounding and evidence gates. It does not combine unlike quote-currency P&L, and even a `PAPER_REVIEW_CANDIDATE` is only a human-review prompt. It is not permission for real execution.

Build 4.2 reconciliation reports local consistency issues but never modifies the ledger. Both paper automation and the existing protection monitor are process-local; deployments with more than one API process are unsupported until a shared worker/lease design is separately implemented.""")

    inventory = read_text("docs/FILE_AND_FUNCTION_INVENTORY.md")
    inventory = append_once(inventory, MARKER, """## Combined Builds 3.8.0–4.3.0 additions

- `apps/api/app/services/automation_store.py`: automation schema; default-OFF persisted settings; bounded validation (including whole-number controls); append-only automation events; idempotent candidate attempts; replay and forward-report persistence.
- `apps/api/app/services/strategy_council.py`: specialist evaluation, rule votes and candidate council snapshot.
- `apps/api/app/services/historical_trade_replay.py`: date/source validation, local archive coverage inspection, next-bar-open trade simulation, stop-first OHLC exits, per-trade ledger, per-pair equity/drawdown and saved replay reads.
- `apps/api/app/services/paper_automation.py`: explicit single-process worker, current-source verification, candidate idempotency, risk sizing/preflight, paper order creation, protection attachment, fail-closed pause and manual stop/reset.
- `apps/api/app/services/paper_recovery.py`: read-only local attempt/position/protection reconciliation.
- `apps/api/app/services/paper_forward_validation.py`: closed-paper-trade normalization, per-pair/aggregate diagnostic metrics and persisted assessment.
- `apps/api/app/api/automation_platform.py`: council, controls, worker, events, attempts, recovery, historical coverage/replay and forward-assessment endpoints.
- `apps/dashboard/src/AutomationCenterPanel.tsx` and `automation-center.css`: controls, council votes, worker/monitor status, recovery report, replay form/history and paper-forward evidence.
- `docs/NEXORA_3.8_TO_4.3_COMBINED_SPEC.md`: milestone scope, local history-data requirements, architecture and safety boundaries.

This release adds no Python or JavaScript third-party dependency. Run the combined focused tests listed in `README-BUILD-3.8-4.3-APPLY.txt`, then the complete project suite and dashboard production build.""")

    master = read_text("Everything about project/Everythign about Project.txt")
    if "Version: 2.2.0" in master:
        master = master.replace("Version: 2.2.0", "Version: 4.3.0", 1)
    master = append_once(master, MARKER, """NEXORA COMBINED BUILDS 3.8.0–4.3.0 — STRATEGY COUNCIL, PAPER AUTOMATION AND EVIDENCE

Base revision: c45fd654bf66b96c39c38fda2a6f57de5cb1df5d

Build 3.8.0 adds an explainable deterministic specialist council. It evaluates data readiness, market regime, EMA alignment, short-term momentum and broker spread. Live news context abstains because no live news adapter is connected to this candidate pipeline. The result is only qualification for independent risk review.

Build 3.9.0 adds persistent global paper automation controls, default OFF. Controls are independently saved and the worker requires a separate arm action. Existing portfolio risk and configured realized-loss/drawdown circuit breakers remain authoritative.

Build 4.0.0 adds detailed historical trade replay over locally archived OHLC bars, storing per-trade entries/exits, stop/target levels, exit reasons, costs, quote-currency P&L and per-pair equity/drawdown curves. The local-archive coverage inspector reports valid bars and requires at least 60 per pair/range. Entries use next-bar open; if a stop and target are both touched in one candle, stop is assumed first. Unlike quote currencies are not aggregated.

Build 4.1.0 adds an explicitly armed single-process Live-Paper strategy worker. It uses active broker quote snapshots, candidate council approval, current USD conversion sizing, existing portfolio/circuit-breaker checks, unique candidate idempotency, the existing paper order ledger and local SL/TP protection. The worker remains bound to the broker/provider identity active at arm time; a source switch/disconnect fail-closes new entries. It checks monitor assumptions and can re-arm the local protection monitor for matching existing protected paper positions after an operator explicitly arms the worker following API restart. Disabling the global policy signals the worker to stop. It never sends a real broker order and does not auto-start at API launch.

Build 4.2.0 adds fail-closed pause on worker errors, local reconciliation of automation attempts/positions/protection and append-only audit events. Reconciliation is read-only. The worker/monitor design supports one local API process only.

Build 4.3.0 adds persistent paper-forward evidence reports based on closed simulated positions. Returns are normalized per entry notional; results are not account equity, consolidated USD P&L, profitability proof or permission for real trading.

HISTORICAL DATA REQUIREMENT
Historical replay needs a sufficient, complete local bar archive for every selected pair/timeframe/date range. This combined package does not download historical data. Use the existing Data Hub/local archive pipeline; any future provider backfill must be explicitly reviewed for coverage, data rights, AWS costs and limits. Synthetic demo fixtures are never performance evidence.

SAFETY
Automation is default OFF. It requires the existing realized daily-loss/drawdown circuit breaker to be configured and enabled. The existing process-local paper protection monitor separately manages local simulated protective checks. Stopping new entries does not stop the protection monitor. No live account information, credentials or real broker order route is added. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILDS_3_8_TO_4_3""")

    pyproject = read_text("pyproject.toml")
    pyproject = replace_once(pyproject, 'version = "3.4.0"', 'version = "4.3.0"', "Python project version")

    prepared = {
        ROOT / "apps/dashboard/src/App.tsx": app,
        ROOT / "apps/api/app/main.py": main,
        ROOT / "README.md": readme,
        ROOT / "apps/api/README.md": api_readme,
        ROOT / "docs/IMPLEMENTATION_STATUS.md": implementation,
        ROOT / "docs/SAFETY_AND_LIMITS.md": safety,
        ROOT / "docs/PRODUCT_WORKSPACE_SPEC.md": product_spec,
        ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md": inventory,
        ROOT / "Everything about project/Everythign about Project.txt": master,
        ROOT / "pyproject.toml": pyproject,
    }

    # Prevent accidental replacement of existing new-release files before any writes.
    payload_files = [path for path in OVERLAY.rglob("*") if path.is_file() and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts and path.suffix != ".pyc"]
    for source in payload_files:
        relative = source.relative_to(OVERLAY)
        target = ROOT / relative
        if target.exists() and target not in prepared:
            raise RuntimeError(f"Target already exists and is not part of this release patch: {relative}")

    # Stage all source payloads and patched text in temporary files, then replace atomically.
    staged: list[tuple[Path, Path]] = []
    try:
        for source in payload_files:
            relative = source.relative_to(OVERLAY)
            target = ROOT / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".nexora-4.3-tmp")
            shutil.copy2(source, temporary)
            staged.append((temporary, target))
        for target, content in prepared.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".nexora-4.3-tmp")
            temporary.write_text(content, encoding="utf-8", newline="\n")
            staged.append((temporary, target))
        for temporary, target in staged:
            temporary.replace(target)
    except Exception:
        for temporary, _ in staged:
            if temporary.exists():
                temporary.unlink()
        raise

    shutil.rmtree(OVERLAY)
    print("Nexora combined Builds 3.8.0–4.3.0 applied successfully.")
    print("- 3.8: explainable specialist strategy council; no calibrated probabilities.")
    print("- 3.9: persistent global paper controls; disabled by default.")
    print("- 4.0: local archive coverage inspection and per-trade historical replay; no downloads.")
    print("- 4.1: explicitly armed, single-process automated Live-Paper worker with local protection.")
    print("- 4.2: fail-closed worker recovery and read-only ledger reconciliation.")
    print("- 4.3: persisted paper-forward evidence report; no real-trading approval.")
    print("- No new packages, market downloads, broker account reads or real broker order route.")
    print("- No commit, push, branch or pull request was created.")
    print("Run focused tests, the full backend suite and dashboard production build before direct push to main.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"COMBINED BUILDS 3.8–4.3 NOT APPLIED: {exc}", file=sys.stderr)
        raise SystemExit(1)
