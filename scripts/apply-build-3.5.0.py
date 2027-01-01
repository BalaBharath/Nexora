from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_BASE = "fcbc938224e6dd96593658185df575b72585c81d"
APP_MARKER = "NEXORA_BUILD_3_5_0_TRADING_COCKPIT"


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True, capture_output=True, check=False
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one {label} anchor; found {count}. No files were changed.")
    return source.replace(old, new, 1)


def append_once(source: str, marker: str, addition: str, label: str) -> str:
    if marker in source:
        return source
    if not source.endswith("\n"):
        source += "\n"
    return source + "\n" + addition.rstrip() + "\n"


def main() -> int:
    if git("branch", "--show-current") != "main":
        raise RuntimeError("Build 3.5.0 must be applied directly on main. Switch to main; no feature branch or PR is used.")
    head = git("rev-parse", "HEAD")
    if head != EXPECTED_BASE:
        raise RuntimeError(
            "Unexpected base revision.\n"
            f"Expected: {EXPECTED_BASE}\nActual:   {head}\n"
            "Synchronize main and use the overlay made for the matching release."
        )
    app_path = ROOT / "apps/dashboard/src/App.tsx"
    component_path = ROOT / "apps/dashboard/src/TradingCockpit.tsx"
    css_path = ROOT / "apps/dashboard/src/trading-cockpit.css"
    for required in (app_path, component_path, css_path):
        if not required.is_file():
            raise RuntimeError(f"Required overlay file is missing: {required.relative_to(ROOT)}")

    app = app_path.read_text(encoding="utf-8")
    if APP_MARKER in app:
        print("Nexora Build 3.5.0 is already applied; no files changed.")
        return 0

    tracked_changes = git("status", "--porcelain", "--untracked-files=no")
    if tracked_changes:
        raise RuntimeError("Tracked local changes are present. Commit or safely set them aside before applying this release.\n" + tracked_changes)

    app = replace_once(
        app,
        "import LiveIntelligencePanel from './LiveIntelligencePanel'\n",
        "import LiveIntelligencePanel from './LiveIntelligencePanel'\nimport TradingCockpit from './TradingCockpit'\n",
        "dashboard import",
    )
    app = replace_once(
        app,
        "type Page = 'Overview' | 'Market Monitor'",
        "type Page = 'Trading Cockpit' | 'Overview' | 'Market Monitor'",
        "page type",
    )
    app = replace_once(
        app,
        "  { page: 'Overview', description: 'System snapshot and activity', group: 'Workspace' },\n",
        "  { page: 'Trading Cockpit', description: 'Unified chart, market context and paper ledger', group: 'Workspace' },\n  { page: 'Overview', description: 'System snapshot and activity', group: 'Workspace' },\n",
        "workspace navigation",
    )
    app = replace_once(
        app,
        "  const renderPage = () => {\n",
        "  const renderPage = () => {\n    if (page === 'Trading Cockpit') return <><PageHeading eyebrow=\"BUILD 3.5.0 / UNIFIED WORKSPACE\" title=\"Trading cockpit\" subtitle=\"One mode-aware workspace for archived candles, broker-scoped live-paper data, research context and the simulated execution ledger.\" /><TradingCockpit mode={mode} /></>\n",
        "Trading Cockpit render route",
    )
    app = app.replace("import TradingCockpit from './TradingCockpit'\n", f"/* {APP_MARKER} */\nimport TradingCockpit from './TradingCockpit'\n", 1)

    files: dict[Path, str] = {app_path: app}

    readme = ROOT / "README.md"
    readme_text = readme.read_text(encoding="utf-8")
    readme_text = readme_text.replace(
        "**Release:** Builds 2.9.0–3.1.0 — Managed Paper Protection Monitoring",
        "**Release:** Build 3.5.0 — Unified Trading Cockpit Foundation",
        1,
    )
    files[readme] = append_once(readme_text, "NEXORA_BUILD_3_5_0_TRADING_COCKPIT", """## Build 3.5.0 — unified trading cockpit foundation

Adds a dedicated, read-only Trading Cockpit page shared by the existing Live-Real, Live-Paper and Historical-Paper mode selector. It renders a lightweight SVG candlestick chart with EMA20/EMA50 overlays, basic RSI context, active live-paper entry markers, mode-specific data provenance, live research-only candidates, and a read-only positions/orders/fills view.

Live-Paper candles and ledger rows are filtered to the currently connected MT5 provider/broker identity; no broker streams are blended. The operator can explicitly build completed OHLC bars from already-recorded ticks. Historical Paper and Live-Real reference views read the existing local OHLC archive; Live-Real is visibly locked and the chart is labelled archive-only. No new API service, market download, third-party package or real order route is introduced.

This is the cockpit foundation, not a complete execution terminal: the chart does not yet render historical trade-by-trade fills, persistent protective-level overlays, an equity curve, or editable order tickets. Existing Live Paper controls remain in their existing workspace. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT""", "README release note")

    api_readme = ROOT / "apps/api/README.md"
    api_text = api_readme.read_text(encoding="utf-8")
    files[api_readme] = append_once(api_text, "NEXORA_BUILD_3_5_0_TRADING_COCKPIT", """## Build 3.5.0 dashboard data paths

The Trading Cockpit is a frontend-only composition over existing read endpoints:
- `GET /api/market/bars` for local archived OHLC bars in Historical Paper and archive-reference mode.
- `GET /api/live-market/status` and `GET /api/live-market/bars` for currently connected broker-scoped Live-Paper quotes and completed bars.
- `POST /api/live-market/bars/build` only after the operator presses **Build bars from recorded ticks**; it reads locally recorded ticks and writes completed/revised bars.
- `GET /api/live-market/intelligence/snapshot` for read-only research candidates.
- `GET /api/live-market/paper/state` for read-only simulated positions, orders and fills.
- `GET /api/historical-paper/runs` for saved historical simulation summaries.

No new API route is added. The dashboard does not send paper orders, close positions, access MT5 account information or create real broker orders.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT""", "API README release note")

    status_doc = ROOT / "docs/IMPLEMENTATION_STATUS.md"
    status_text = status_doc.read_text(encoding="utf-8")
    files[status_doc] = append_once(status_text, "NEXORA_BUILD_3_5_0_TRADING_COCKPIT", """## Build 3.5.0 — unified Trading Cockpit foundation

Implemented:
- A dedicated cockpit navigation page using the existing three-mode top-level switch.
- Lightweight, dependency-free SVG candlesticks with EMA20/EMA50 visual overlays and RSI14 context.
- Historical Paper chart reads from the same local OHLC archive used by the existing historical-paper runner.
- Live-Paper chart reads completed bars from the connected MT5 provider/broker only; disconnected state clears the live view rather than presenting old quotes as live.
- Explicit completed-bar build action from already-recorded ticks, plus a 15-second read-only refresh while Live-Paper is selected.
- Live intelligence candidates and paper positions/orders/fills shown read-only; open-position entry levels can be overlaid on the chart.
- Live-Real remains locked and uses only clearly labelled archived reference candles.

Not implemented in 3.5.0: real execution, order tickets, historical per-trade replay overlays, protective SL/TP chart lines, portfolio equity curve, multi-source selector or new provider/API services.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT""", "implementation status note")

    inventory_doc = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    inventory_text = inventory_doc.read_text(encoding="utf-8")
    files[inventory_doc] = append_once(inventory_text, "NEXORA_BUILD_3_5_0_TRADING_COCKPIT", """## Build 3.5.0 additions

- `apps/dashboard/src/TradingCockpit.tsx` — mode-aware read-only chart workspace; loads archived bars, source-filtered live quote bars, live research candidates, simulated ledger records and historical run summaries.
- `apps/dashboard/src/trading-cockpit.css` — responsive cockpit layout and SVG chart presentation.
- `apps/dashboard/src/App.tsx` — adds the Trading Cockpit page to Workspace navigation and passes the selected execution mode into the cockpit.

The cockpit reuses existing API routes; no backend service or database schema is added.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT""", "file inventory note")

    safety_doc = ROOT / "docs/SAFETY_AND_LIMITS.md"
    safety_text = safety_doc.read_text(encoding="utf-8")
    safety_text = safety_text.replace("# Safety, scope and limitations — Build 3.1.0", "# Safety, scope and limitations — Build 3.5.0", 1)
    files[safety_doc] = append_once(safety_text, "NEXORA_BUILD_3_5_0_TRADING_COCKPIT", """## Build 3.5.0 cockpit boundaries

- Trading Cockpit is read-only. It adds no order-entry, order-close or order-edit action.
- Live-Paper bars are filtered by the current connected MT5 provider ID and broker label. When disconnected, the cockpit clears live bars and does not label old snapshots as current.
- The explicit bar-build button processes only locally recorded ticks. It does not connect MT5, start the recorder or download data.
- Historical Paper/Live-Real reference candles use the existing local OHLC archive. Live-Real is locked; those candles are not a real-time feed.
- EMA/RSI values and candidate labels are research context, not calibrated probabilities or recommendations. The chart's EMA overlays are visual only.
- The order/position/fill ledger is observational and scoped to the selected pair and active broker source. P&L remains in the existing simulator currency semantics.
- No third-party charting dependency, cloud service, paid API, account read or broker order route is added. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT""", "safety note")

    handoff = ROOT / "Everything about project/Everythign about Project.txt"
    handoff_text = handoff.read_text(encoding="utf-8")
    files[handoff] = append_once(handoff_text, "NEXORA_BUILD_3_5_0_TRADING_COCKPIT", """NEXORA BUILD 3.5.0 — UNIFIED TRADING COCKPIT FOUNDATION

A dedicated Trading Cockpit page now uses the existing Live-Real / Live-Paper / Historical-Paper mode switch. It displays local archive or active-broker scoped live-paper candlesticks, EMA20/EMA50 overlays, basic RSI context, research-only candidates, open simulated positions and read-only order/fill history. Live-Paper mode uses only the currently connected provider/broker series; disconnected mode does not present old data as live. Completed bars can be explicitly built from locally recorded ticks.

Live-Real remains locked. This is not a complete execution terminal: historical per-trade fill markers, protective-level overlays, an equity curve and editable tickets remain future work. No new backend routes, paid APIs, external data downloads or real broker execution are introduced. `LIVE_TRADING_ENABLED` remains false.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT""", "project handoff note")

    # Prepare every target before writing so a missing anchor never leaves a partial update.
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".nexora-tmp")
        temporary.write_text(content, encoding="utf-8", newline="\n")
        temporary.replace(path)

    print("Nexora Build 3.5.0 applied successfully.")
    print("- Added a mode-aware, read-only Trading Cockpit with SVG candles and EMA overlays.")
    print("- Live-Paper data is scoped to the currently connected broker/provider.")
    print("- Historical and Live-Real reference candles use the local archive; Live-Real remains locked.")
    print("- Reused existing APIs; no backend routes, schema migrations, new packages or downloads.")
    print("- No broker orders, account reads, commits, pushes, branches or PRs performed.")
    print("Run focused checks, the full backend test suite and dashboard production build before pushing main.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BUILD 3.5.0 NOT APPLIED: {exc}", file=sys.stderr)
        raise SystemExit(1)
