from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "overlay"
EXPECTED_BASE = "e0a87847a7b7016ce50cf5736bc62e69d765c568"
APP_MARKER = "NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION"


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True, capture_output=True, check=False
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def append_once(source: str, marker: str, addition: str, label: str) -> str:
    if marker in source:
        return source
    if not source.endswith("\n"):
        source += "\n"
    return source + "\n" + addition.rstrip() + "\n"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(
            f"Expected exactly one {label} anchor; found {count}. No project files were changed."
        )
    return source.replace(old, new, 1)


def main() -> int:
    target_component = ROOT / "apps/dashboard/src/TradingCockpit.tsx"
    if target_component.is_file() and APP_MARKER in target_component.read_text(encoding="utf-8"):
        print("Nexora Build 3.6.0 is already applied; no files changed.")
        return 0

    if git("branch", "--show-current") != "main":
        raise RuntimeError("Build 3.6.0 must be applied directly on main. No feature branch or PR is used.")
    actual_base = git("rev-parse", "HEAD")
    if actual_base != EXPECTED_BASE:
        raise RuntimeError(
            "Unexpected base revision.\n"
            f"Expected: {EXPECTED_BASE}\nActual:   {actual_base}\n"
            "Synchronize main and use the overlay made for the matching release."
        )

    tracked_changes = git("status", "--porcelain", "--untracked-files=no")
    if tracked_changes:
        raise RuntimeError(
            "Tracked local modifications are present. Commit or safely set them aside before applying.\n"
            + tracked_changes
        )

    source_files = {
        target_component: OVERLAY / "TradingCockpit.tsx",
        ROOT / "apps/dashboard/src/trading-cockpit.css": OVERLAY / "trading-cockpit.css",
        ROOT / "docs/PRODUCT_WORKSPACE_SPEC.md": OVERLAY / "PRODUCT_WORKSPACE_SPEC.md",
        ROOT / "docs/BUILD_3.6.0_HANDOFF.txt": OVERLAY / "BUILD_3.6.0_HANDOFF.txt",
    }
    for source in source_files.values():
        if not source.is_file():
            raise RuntimeError(f"Required overlay file is missing: {source.relative_to(ROOT)}")

    if (ROOT / "docs/PRODUCT_WORKSPACE_SPEC.md").exists():
        existing = (ROOT / "docs/PRODUCT_WORKSPACE_SPEC.md").read_text(encoding="utf-8")
        if "NEXORA_PRODUCT_WORKSPACE_SPEC_V1" not in existing:
            raise RuntimeError("docs/PRODUCT_WORKSPACE_SPEC.md already exists and is not this Nexora spec. Refusing to overwrite it.")
    if (ROOT / "docs/BUILD_3.6.0_HANDOFF.txt").exists():
        existing = (ROOT / "docs/BUILD_3.6.0_HANDOFF.txt").read_text(encoding="utf-8")
        if APP_MARKER not in existing:
            raise RuntimeError("docs/BUILD_3.6.0_HANDOFF.txt already exists with different content. Refusing to overwrite it.")

    updates: dict[Path, str] = {}
    for target, source in source_files.items():
        updates[target] = source.read_text(encoding="utf-8")

    readme = ROOT / "README.md"
    readme_text = readme.read_text(encoding="utf-8")
    readme_text = replace_once(
        readme_text,
        "**Release:** Build 3.5.0 — Unified Trading Cockpit Foundation",
        "**Release:** Build 3.6.0 — Seven-Pair Opportunity Monitor and Multi-Timeframe Workstation",
        "README release line",
    )
    updates[readme] = append_once(
        readme_text,
        "NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION",
        """## Build 3.6.0 — seven-pair opportunity monitor and multi-timeframe workstation

Adds a seven-pair 1m monitor and a click-through selected-pair workstation. Candidate cards use the existing deterministic live-research `signal_strength`, displayed as rule strength rather than win probability. The current leader is kept unless it disappears or another candidate leads by at least eight strength points. The detailed workspace contains analysis/reasoning on the left, five timeframe panes in the center, and broker quote / paper order / fill context on the right.

The 1m, 5m, 15m and 1h charts reuse existing APIs. The 30m chart is derived from exactly six consecutive complete 5m candles; missing intervals are not filled. Existing open paper position entry levels, saved protection levels and recorded paper fill markers are drawn when they fall within the visible chart range. Live-Paper records are filtered to the active provider and broker. Historical and Live-Real views use only local archive candles, with Live-Real still locked.

This is a read-only monitor/workstation. It does not run autonomous agents, approve trades, submit or close paper orders, connect a real account, persist disappearing opportunity alerts, provide global Forex market depth, or create historical per-trade replay/equity curves. `LIVE_TRADING_ENABLED` remains false.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION""",
        "README Build 3.6.0 note",
    )

    api_readme = ROOT / "apps/api/README.md"
    api_text = api_readme.read_text(encoding="utf-8")
    updates[api_readme] = append_once(
        api_text,
        "NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION",
        """## Build 3.6.0 dashboard reads

The seven-pair monitor reuses `GET /api/live-market/status`, `GET /api/live-market/intelligence/snapshot?timeframe=1m`, source-scoped `GET /api/live-market/bars`, `GET /api/live-market/paper/state` and `GET /api/risk/protection`. Historical and locked reference views reuse `GET /api/market/bars`. Bar building remains an explicit user action through the existing `POST /api/live-market/bars/build` route for 1m, 5m, 15m and 1h.

No backend route, database migration or package is added in this release. The dashboard's polling is bounded to the selected local workstation and uses the existing local API. It does not place or modify orders.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION""",
        "API README Build 3.6.0 note",
    )

    status_doc = ROOT / "docs/IMPLEMENTATION_STATUS.md"
    status_text = status_doc.read_text(encoding="utf-8")
    updates[status_doc] = append_once(
        status_text,
        "NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION",
        """## Build 3.6.0 — opportunity monitor and multi-timeframe workstation

Implemented in the dashboard: seven-pair completed-1m overview cards; read-only candidate ordering from existing 1m live-intelligence output; 8-point leader hysteresis; click-through analysis / chart / quote-ledger layout; 1m, 5m, 15m, derived 30m and 1h charts; visible open-position entry, configured paper protection and recorded fill markers; manual multi-timeframe bar build. Live data remains provider/broker scoped.

Not implemented: autonomous agent execution, automated order routing, historical per-trade replay, persistent opportunity alerts/notifications, WebSockets, centralized FX depth, calibrated probability, equity curve or live-real execution. Candidate rule-strength is not win probability. The UI remains read-only.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION""",
        "implementation status Build 3.6.0 note",
    )

    inventory_doc = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    inventory_text = inventory_doc.read_text(encoding="utf-8")
    updates[inventory_doc] = append_once(
        inventory_text,
        "NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION",
        """## Build 3.6.0 dashboard changes

- `apps/dashboard/src/TradingCockpit.tsx` — seven-pair 1m monitor, candidate ordering, source-scoped data loading, five-timeframe selected-pair view and read-only quote/ledger sidebars.
- `apps/dashboard/src/trading-cockpit.css` — responsive pair-monitor cards, three-zone workstation and five-chart layout.
- `docs/PRODUCT_WORKSPACE_SPEC.md` — agreed product target, architecture, safety gates, current implementation boundary and future requirements.

No backend Python source, route, schema or dependency changes are part of this release.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION""",
        "file inventory Build 3.6.0 note",
    )

    safety_doc = ROOT / "docs/SAFETY_AND_LIMITS.md"
    safety_text = safety_doc.read_text(encoding="utf-8")
    safety_text = replace_once(
        safety_text,
        "# Safety, scope and limitations — Build 3.5.0",
        "# Safety, scope and limitations — Build 3.6.0",
        "safety document release heading",
    )
    updates[safety_doc] = append_once(
        safety_text,
        "NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION",
        """## Build 3.6.0 workstation boundaries

- Candidate strength is scaled from the existing deterministic research rule output. It is not a calibrated probability, expected return or evidence of profitability.
- The current leader is held unless it is no longer represented by a candidate or a challenger exceeds it by at least 0.08 on the 0–1 rule-strength scale.
- Live charts, quote fields, positions and fills must match the currently connected MT5 provider and broker identity. Disconnected Live-Paper mode must not fall back to archive candles.
- Historical and Live-Real chart panes use local archive bars; Live-Real remains locked and these bars are not a live feed.
- The 30m pane is a display aggregation from six consecutive complete 5m bars. Missing intervals are withheld, not interpolated.
- SL/TP overlays display previously stored live-paper protection records. They are not broker-side stops and are not monitored by this UI. Existing monitor behavior and its limitations continue to apply.
- Forex bid/ask and any depth are source-specific OTC broker information. Do not describe it as a consolidated global order book or global traded volume.
- The screen is read-only. It does not create, modify, close or route paper/real orders, start the recorder automatically, or run autonomous agents.
- No historical per-trade replay, persistent candidate alert store, calibrated win probability, WebSocket stream or portfolio equity curve is introduced.
- `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION""",
        "safety Build 3.6.0 note",
    )

    handoff = ROOT / "Everything about project/Everythign about Project.txt"
    handoff_text = handoff.read_text(encoding="utf-8")
    updates[handoff] = append_once(
        handoff_text,
        "NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION",
        """NEXORA BUILD 3.6.0 — SEVEN-PAIR OPPORTUNITY MONITOR AND MULTI-TIMEFRAME WORKSTATION

The Trading Cockpit now opens on a seven-pair 1m overview. It ranks the current research candidates using existing deterministic rule strength and moves the top candidate into focus while retaining the other six pairs. Leader changes use an 8-point strength margin unless the incumbent no longer qualifies. Clicking a pair opens three zones: analysis/reasoning on the left, 1m/5m/15m/30m/1h charts in the center, and broker-specific quote / existing paper ledger information on the right.

The 30m view is derived only from six consecutive full 5m bars. Existing open paper-position entry levels, saved stop/target protections and recorded entry/exit fills may be drawn when their times/prices are visible. The view is read-only and live records remain scoped to the connected MT5 provider/broker. Historical/Live-Real reference charts use local archives; Live-Real stays locked.

The complete product architecture is documented in docs/PRODUCT_WORKSPACE_SPEC.md. Still future work: persistent opportunity alerts, push notifications, autonomous agent orchestration, synchronized chart interactions, historical per-trade replay, equity/drawdown curves, WebSocket data distribution, real market-depth feeds and any legal/technical review for real execution. Candidate rule strength is not a probability. `LIVE_TRADING_ENABLED` remains false.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION""",
        "project handoff Build 3.6.0 note",
    )

    # Prepare all writes before replacing any target, so anchor validation cannot
    # leave a partially applied update. All destinations are known project paths.
    for target, content in updates.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".nexora-tmp")
        temporary.write_text(content, encoding="utf-8", newline="\n")
        temporary.replace(target)

    # Remove only the four helper payload files copied into the project. This
    # prevents the temporary overlay sources from being accidentally committed.
    for source in source_files.values():
        source.unlink(missing_ok=True)
    try:
        OVERLAY.rmdir()
    except OSError:
        pass

    print("Nexora Build 3.6.0 applied successfully.")
    print("- Replaced the cockpit with a seven-pair 1m research opportunity monitor.")
    print("- Added a click-through analysis / five-timeframe chart / quote-ledger workstation.")
    print("- 30m candles are derived only from six consecutive complete 5m bars.")
    print("- Existing live-paper data remains scoped to the connected provider and broker.")
    print("- The full product target and explicit future-work boundaries are recorded in docs/PRODUCT_WORKSPACE_SPEC.md.")
    print("- No backend routes, schema migrations, dependencies, downloads or broker execution were added.")
    print("- No commits, pushes, branches or pull requests were performed.")
    print("Run the full backend tests and dashboard production build, then inspect the UI before committing to main.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BUILD 3.6.0 NOT APPLIED: {exc}", file=sys.stderr)
        raise SystemExit(1)
