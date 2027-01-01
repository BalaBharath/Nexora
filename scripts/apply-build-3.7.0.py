from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_BASE = "c0ff57b17d9e9e7a5b03bdfd43aad2b056bc906f"
APP_MARKER = "NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL"
OVERLAY = ROOT / "overlay"


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one {label} anchor; found {count}. No project files were changed.")
    return source.replace(old, new, 1)


def append_once(source: str, marker: str, addition: str, label: str) -> str:
    if marker in source:
        return source
    if not source.endswith("\n"):
        source += "\n"
    return source + "\n" + addition.rstrip() + "\n"


def read_text(path: Path) -> str:
    if not path.is_file():
        raise RuntimeError(f"Required project file is missing: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def main() -> int:
    if git("branch", "--show-current") != "main":
        raise RuntimeError("Build 3.7.0 must be applied directly on main. No feature branch or PR is used.")
    head = git("rev-parse", "HEAD")
    if head != EXPECTED_BASE:
        raise RuntimeError(
            "Unexpected base revision.\n"
            f"Expected: {EXPECTED_BASE}\nActual:   {head}\n"
            "Synchronize main and use the overlay made for the matching release."
        )

    app_path = ROOT / "apps/dashboard/src/App.tsx"
    main_path = ROOT / "apps/api/app/main.py"
    app_source = read_text(app_path)
    if APP_MARKER in app_source:
        print("Nexora Build 3.7.0 is already applied; no files changed.")
        return 0

    tracked_changes = git("status", "--porcelain", "--untracked-files=no")
    if tracked_changes:
        raise RuntimeError("Tracked local modifications are present. Commit or safely set them aside first.\n" + tracked_changes)

    required_overlay = {
        OVERLAY / "opportunity_journal.py": ROOT / "apps/api/app/services/opportunity_journal.py",
        OVERLAY / "opportunity_journal_api.py": ROOT / "apps/api/app/api/opportunity_journal.py",
        OVERLAY / "OpportunityJournalPanel.tsx": ROOT / "apps/dashboard/src/OpportunityJournalPanel.tsx",
        OVERLAY / "opportunity-journal.css": ROOT / "apps/dashboard/src/opportunity-journal.css",
        OVERLAY / "test_opportunity_journal.py": ROOT / "tests/test_opportunity_journal.py",
        OVERLAY / "BUILD_3.7.0_HANDOFF.txt": ROOT / "docs/BUILD_3.7.0_HANDOFF.txt",
    }
    for source in required_overlay:
        if not source.is_file():
            raise RuntimeError(f"Required overlay file is missing: {source.relative_to(ROOT)}")

    # Prepare all edits in memory and validate every anchor before writing any file.
    app_source = replace_once(
        app_source,
        "import TradingCockpit from './TradingCockpit'\n",
        "import TradingCockpit from './TradingCockpit'\n/* " + APP_MARKER + " */\nimport OpportunityJournalPanel from './OpportunityJournalPanel'\n",
        "Trading Cockpit import",
    )
    app_source = replace_once(
        app_source,
        "<TradingCockpit mode={mode} />",
        "<><OpportunityJournalPanel mode={mode} /><TradingCockpit mode={mode} /></>",
        "Trading Cockpit page composition",
    )

    main_source = read_text(main_path)
    main_source = replace_once(
        main_source,
        "from .api.contract_margin import router as contract_margin_router\n",
        "from .api.contract_margin import router as contract_margin_router\nfrom .api.opportunity_journal import router as opportunity_journal_router\n",
        "API router import",
    )
    main_source = replace_once(
        main_source,
        "app.include_router(contract_margin_router)\n",
        "app.include_router(contract_margin_router)\napp.include_router(opportunity_journal_router)\n",
        "API router registration",
    )
    main_source = replace_once(main_source, 'version="3.4.0"', 'version="3.7.0"', "FastAPI release version")
    main_source = replace_once(main_source, '"release": "3.4.0"', '"release": "3.7.0"', "root release value")

    updates: dict[Path, str] = {app_path: app_source, main_path: main_source}

    readme = ROOT / "README.md"
    readme_text = read_text(readme)
    readme_text = replace_once(
        readme_text,
        "**Release:** Build 3.6.0 — Seven-Pair Opportunity Monitor and Multi-Timeframe Workstation",
        "**Release:** Build 3.7.0 — Persistent Opportunity and Data-State Journal",
        "README release heading",
    )
    updates[readme] = append_once(readme_text, "NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL", """## Build 3.7.0 — persistent opportunity and data-state journal

Adds an explicit, append-only research journal for live 1m opportunity snapshots. While the operator enables capture in the Trading Cockpit, the browser requests a read-only snapshot every 15 seconds. The API persists a candidate once per provider/broker/candidate ID, records when a candidate is no longer present after its pair has a READY snapshot, and records data-state transitions. A stale or disconnected pair does not falsely invalidate an earlier candidate.

The journal is observational and does not start the MT5 recorder, run a background worker, create/modify/close paper orders, read broker account information, or enable real execution. Capture pauses when disabled or when the cockpit page is closed. Events are stored locally in SQLite with append-only update/delete protection. No paid APIs, cloud services, external market downloads or new dependencies are added.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL""", "README release note")

    api_readme = ROOT / "apps/api/README.md"
    api_text = read_text(api_readme)
    updates[api_readme] = append_once(api_text, "NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL", """## Build 3.7.0 opportunity journal API

- `POST /api/live-market/opportunity-journal/capture`: explicitly compute the current live 1m research snapshot and append any new candidate/data-state lifecycle events. This endpoint does not submit paper orders.
- `GET /api/live-market/opportunity-journal/events?limit=50`: read recent append-only journal events; optional `symbol` filter.
- `GET /api/live-market/opportunity-journal/status`: report event count, last event time and capture policy.

The dashboard calls capture only while the operator has enabled the journal on the Trading Cockpit. Its 15-second cadence is browser-driven, not a backend worker; closing the page stops capture. A connected current MT5 provider/broker is required to persist live observations. Disconnected snapshots are returned as not-recorded and do not invalidate existing candidates.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL""", "API README note")

    impl = ROOT / "docs/IMPLEMENTATION_STATUS.md"
    impl_text = read_text(impl)
    updates[impl] = append_once(impl_text, "NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL", """## Build 3.7.0 — persistent opportunity lifecycle journal

Implemented in source:
- Append-only SQLite journal with immutable event rows for candidate detection, candidate no-longer-qualified transitions and pair data-state changes.
- Candidate records retain provider/broker identity, symbol, timeframe, strategy, direction, rank, rule strength, regime, bar-close time, reasons and selected feature/quote context.
- Repeated 15-second captures do not duplicate the same candidate for the same provider/broker/candidate ID.
- Candidate invalidation occurs only when that pair's current 1m state is READY; stale, warming-up and disconnected pairs do not erase a candidate from the journal.
- New API read/capture endpoints and a Trading Cockpit panel with explicit Start/Pause capture controls.

Capture is browser-driven while the cockpit is open; no background scheduler or autonomous strategy/order execution is introduced. User-machine test and UI validation are required before commit.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL""", "implementation note")

    safety = ROOT / "docs/SAFETY_AND_LIMITS.md"
    safety_text = read_text(safety)
    updates[safety] = append_once(safety_text, "NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL", """## Build 3.7.0 journal boundaries

- Journal capture is explicit and browser-driven at a 15-second cadence only while enabled on the open Trading Cockpit. Closing the page or pausing capture stops new observations.
- Candidate detection and invalidation are observations from existing deterministic research rules, not trade approvals, probabilities or orders.
- A candidate is marked no-longer-qualified only when its pair has a READY current snapshot. Stale/disconnected/warming-up data cannot falsely invalidate it.
- The journal is a local append-only SQLite event history. It is not a push-notification service, guaranteed alerting system, multi-process scheduler or lossless market-data recorder.
- No paper order is created, modified or closed. No broker account data is read. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL""", "safety note")

    product = ROOT / "docs/PRODUCT_WORKSPACE_SPEC.md"
    product_text = read_text(product)
    updates[product] = append_once(product_text, "NEXORA_PRODUCT_SPEC_BUILD_3_7_0", """## Build 3.7.0 — opportunity lifecycle journal

The Trading Cockpit now has an operator-controlled live opportunity journal. While enabled in Live-Paper, the browser asks the backend to capture the current 1m seven-pair intelligence snapshot every 15 seconds. Candidate detection is persisted once per candidate/provider/broker. When a candidate disappears from a pair's current research output while that pair remains data-READY, a no-longer-qualified event is appended. Pair data-state changes (for example warming-up, stale, ready or live-feed-not-ready) are also recorded only when state transitions.

The event payload retains provider/broker identity, pair, timeframe, strategy, side, rank, rule strength, regime, completed-bar time, reasons and available feature/quote context. The event ledger is append-only and can be inspected after the candidate is no longer current.

This first journal is intentionally browser-driven, not a background service. Capture stops when the operator pauses it or closes the cockpit. A disconnected/stale feed does not invalidate previously detected candidates. No notification delivery, autonomous decision coordinator, paper-order submission or real execution is added. Future milestones may add durable service-side scheduling, alert delivery with acknowledgements, chart event navigation and historical per-trade replay, after separate design and reliability tests.

NEXORA_PRODUCT_SPEC_BUILD_3_7_0""", "product specification note")

    inventory = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    inventory_text = read_text(inventory)
    updates[inventory] = append_once(inventory_text, "NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL", """## Build 3.7.0 additions

- `apps/api/app/services/opportunity_journal.py` — append-only opportunity event schema, source-scoped candidate lifecycle capture, data-state transition capture, invalidation rules, history and status readers.
- `apps/api/app/api/opportunity_journal.py` — explicit capture, recent-event and status endpoints.
- `apps/dashboard/src/OpportunityJournalPanel.tsx` — operator-controlled 15-second capture and event-history display.
- `apps/dashboard/src/opportunity-journal.css` — responsive journal presentation.
- `apps/dashboard/src/App.tsx` — composes the journal into the Trading Cockpit.
- `tests/test_opportunity_journal.py` — source-scoped idempotency key, data-state transition and safe-invalidation helper tests.
- `apps/api/app/main.py` — registers the journal router and updates API release metadata.

The existing project-wide function/count figures at the top of this inventory were not regenerated by this overlay. Do not treat those older figures as Build 3.7.0 totals.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL""", "inventory note")

    master = ROOT / "Everything about project/Everythign about Project.txt"
    master_text = read_text(master)
    master_text = replace_once(master_text, "Version: 2.2.0", "Version: 3.7.0", "master handoff version")
    updates[master] = append_once(master_text, "NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL", """NEXORA BUILD 3.7.0 — PERSISTENT OPPORTUNITY AND DATA-STATE JOURNAL

Verified upstream base when this overlay was prepared:
c0ff57b17d9e9e7a5b03bdfd43aad2b056bc906f (main)

The Trading Cockpit includes an operator-controlled opportunity journal. While
capture is enabled and the Live-Paper cockpit remains open, a browser-driven
15-second capture asks the backend to evaluate the existing seven-pair 1m
research snapshot. Candidate detection is written once per provider/broker and
candidate ID. Candidates that disappear are marked NO_LONGER_QUALIFIED only
when their pair's current data state is READY. Data-state transitions are also
recorded so stale, warming-up and disconnected periods remain visible.

Each event records the source, pair, timeframe, strategy, direction, rule
strength, rank, regime, bar-close time and relevant reason/context. Events are
stored in an append-only SQLite table and can be inspected after the live
candidate has changed or disappeared. The UI offers explicit Start/Pause
controls. Capture stops when paused or when the page is closed; this is not a
backend background worker or a guaranteed notification service.

No market data is downloaded. No recorder is started automatically. No broker
account is read. No paper or real order is created, modified, closed or routed.
LIVE_TRADING_ENABLED remains false.

Local verification required before commit: run `tests/test_opportunity_journal.py`,
full `scripts/run-tests.ps1`, dashboard `npm run build`, inspect the Trading
Cockpit journal in connected and disconnected states, and review git diff.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL""", "master handoff entry")

    # All source/docs are ready; now write through temporary files and publish overlay payloads.
    for target, content in updates.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".nexora-tmp")
        temporary.write_text(content, encoding="utf-8", newline="\n")
        temporary.replace(target)

    for source, target in required_overlay.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    shutil.rmtree(OVERLAY)
    print("Nexora Build 3.7.0 applied successfully.")
    print("- Added append-only candidate lifecycle and pair data-state journal.")
    print("- Added explicit API capture/events/status routes and cockpit Start/Pause controls.")
    print("- Captures current 1m research snapshots every 15 seconds only while enabled and cockpit is open.")
    print("- Stale/disconnected pairs do not invalidate previous opportunities.")
    print("- No orders, recorder auto-start, account reads, data downloads or new dependencies.")
    print("Run focused tests, full backend tests, dashboard production build and UI checks before committing main.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BUILD 3.7.0 NOT APPLIED: {exc}", file=sys.stderr)
        raise SystemExit(1)
