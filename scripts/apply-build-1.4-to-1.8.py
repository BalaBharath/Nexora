from __future__ import annotations

import ast
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "NEXORA_BUILDS_1_4_TO_1_8_LIVE_INTELLIGENCE_STACK"
REQUIRED = [
    "apps/api/app/api/live_research.py",
    "apps/api/app/services/live_intelligence.py",
    "apps/dashboard/src/App.tsx",
    "apps/dashboard/src/DataHub.tsx",
    "apps/dashboard/src/LivePaperPanel.tsx",
    "apps/dashboard/src/LiveRecorderPanel.tsx",
    "apps/dashboard/src/LiveIntelligencePanel.tsx",
    "tests/test_live_intelligence.py",
    "docs/BUILD_1.4.0_HANDOFF.txt",
    "docs/BUILD_1.5.0_HANDOFF.txt",
    "docs/BUILD_1.6.0_HANDOFF.txt",
    "docs/BUILD_1.7.0_HANDOFF.txt",
    "docs/BUILD_1.8.0_HANDOFF.txt",
    "docs/BUILD_1.4_TO_1.8.0_INVENTORY.txt",
]


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def replace_once(path: Path, old: str, new: str, label: str) -> bool:
    content = path.read_text(encoding="utf-8")
    if old not in content:
        if new and new in content:
            return False
        if not new:
            return False
    count = content.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected one source anchor in {path.relative_to(ROOT)}; found {count}.")
    write_text(path, content.replace(old, new, 1))
    return True


def append_once(path: Path, marker: str, block: str) -> bool:
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    if marker in content:
        return False
    write_text(path, content.rstrip() + "\n\n" + marker + "\n\n" + block.strip() + "\n")
    return True


def patch_live_paper_service() -> None:
    path = ROOT / "apps/api/app/services/live_paper.py"
    content = path.read_text(encoding="utf-8")
    create_anchor = '''        quote = _quote(conn, symbol, *(preferred_source or (None, None)))
'''
    create_patch = '''        if preferred_source is None:
            raise ValueError("The MT5 live market-data adapter is disconnected. Connect MT5 before creating a live paper fill.")
        quote = _quote(conn, symbol, *preferred_source)
'''
    content = path.read_text(encoding="utf-8")
    if "if preferred_source is None:" not in content:
        replace_once(path, create_anchor, create_patch, "Require active MT5 source for new paper entries")

    close_anchor = '''    with db_session() as conn:
        replay = conn.execute(
            "SELECT * FROM live_paper_fills WHERE idempotency_key=?", (idempotency_key,)
'''
    close_patch = '''    active_source = _current_source()
    with db_session() as conn:
        replay = conn.execute(
            "SELECT * FROM live_paper_fills WHERE idempotency_key=?", (idempotency_key,)
'''
    content = path.read_text(encoding="utf-8")
    if "active_source = _current_source()" not in content:
        replace_once(path, close_anchor, close_patch, "Resolve active MT5 source before paper close transaction")

    position_anchor = '''        if not position:
            raise ValueError("Open live paper position not found.")
        quote = _quote(conn, position["symbol"], position["provider_id"], position["broker_label"])
'''
    position_patch = '''        if not position:
            raise ValueError("Open live paper position not found.")
        if active_source is None:
            raise ValueError("The MT5 live market-data adapter is disconnected. Reconnect MT5 before closing a live paper position.")
        position_source = (str(position["provider_id"]), str(position["broker_label"]))
        if active_source != position_source:
            raise ValueError("The active MT5 broker source differs from the position entry source. Reconnect the original broker before closing this paper position.")
        quote = _quote(conn, position["symbol"], position["provider_id"], position["broker_label"])
'''
    content = path.read_text(encoding="utf-8")
    if "position_source = (str(position[" not in content:
        replace_once(path, position_anchor, position_patch, "Require same active MT5 source for paper exits")


def patch_dashboard_app() -> None:
    path = ROOT / "apps/dashboard/src/App.tsx"
    content = path.read_text(encoding="utf-8")
    old_import = "import DataHub from './DataHub'\n"
    new_import = (
        old_import
        + "import LiveMarketPanel from './LiveMarketPanel'\n"
        + "import LiveRecorderPanel from './LiveRecorderPanel'\n"
        + "import LivePaperPanel from './LivePaperPanel'\n"
        + "import LiveIntelligencePanel from './LiveIntelligencePanel'\n"
    )
    if "import LiveIntelligencePanel from './LiveIntelligencePanel'" not in content:
        replace_once(path, old_import, new_import, "Add live panels to primary dashboard")

    old_description = "description: 'Paper fills using a live feed. No live market-data adapter is connected in this build.'"
    new_description = "description: 'MT5 quote bridge, continuous tick recorder, live-quote paper fills and read-only strategy research.'"
    replace_once(path, old_description, new_description, "Remove obsolete Live-Paper mode description")

    old_notify = "    if (nextMode === 'LIVE_PAPER') notify('Live-paper requires a connected live market-data provider. None is configured yet.')\n"
    content = path.read_text(encoding="utf-8")
    if old_notify in content:
        write_text(path, content.replace(old_notify, "", 1))

    old_live = '''  const renderLivePaper = () => <>
    <PageHeading eyebrow="LIVE PAPER ENVIRONMENT" title="Live paper trading" subtitle="This mode will simulate orders against a live market-data feed. It does not use real capital." />
    <div className="nx-mode-lock"><div className="nx-lock-icon"><Icon name="pulse" /></div><div><span className="nx-eyebrow">FEED NOT CONNECTED</span><h2>Live market data is not configured yet</h2><p>The current release has no connected Forex broker/MT5 streaming adapter. Imported CSVs and synthetic demo bars are historical records—not live prices—so automated paper execution is intentionally paused.</p><div className="nx-inline-stats"><span><b>Paper simulator</b><Status value="AVAILABLE" /></span><span><b>Live data collector</b><Status value="NOT_CONFIGURED" /></span><span><b>Real broker orders</b><Status value="DISABLED" /></span></div></div></div>
    <div className="nx-grid-2"><div className="nx-panel"><span className="nx-eyebrow">NEXT CONNECTION</span><h2>Forex data providers</h2><p>Broker-specific MT5 live feed candidate plus a separate historical tick and quote archive. Neither provider is connected yet.</p></div><div className="nx-panel"><span className="nx-eyebrow">NEXT CONNECTION</span><h2>Forex microstructure</h2><p>Broker-specific bid/ask, spread and available market-book data. OTC spot Forex has no single consolidated global order book.</p></div></div>
  </>
'''
    new_live = '''  const renderLivePaper = () => <>
    <PageHeading eyebrow="LIVE PAPER ENVIRONMENT" title="Live paper trading" subtitle="Connect the local MT5 quote bridge, record fresh broker ticks, and simulate fills against the active broker's bid/ask. No real broker orders are sent." />
    <div className="nx-callout"><Icon name="shield" /><div><b>Recorded-quote simulation only</b><span>Connect MT5, start the continuous tick recorder and wait for a fresh valid quote. The paper simulator reads the same active provider/broker stream. A disconnected or stale feed blocks new fills. Live broker execution remains disabled.</span></div></div>
    <LiveMarketPanel />
    <LiveRecorderPanel />
    <LivePaperPanel />
    <LiveIntelligencePanel />
  </>
'''
    replace_once(path, old_live, new_live, "Replace obsolete Live-Paper hard lock with actual MT5 workflow")


def patch_data_hub() -> None:
    path = ROOT / "apps/dashboard/src/DataHub.tsx"
    content = path.read_text(encoding="utf-8")
    if "import LiveIntelligencePanel from './LiveIntelligencePanel'" not in content:
        replace_once(
            path,
            "import LivePaperPanel from './LivePaperPanel'\n",
            "import LivePaperPanel from './LivePaperPanel'\nimport LiveIntelligencePanel from './LiveIntelligencePanel'\n",
            "Wire live intelligence in Data Hub",
        )
    content = path.read_text(encoding="utf-8")
    if "<LiveIntelligencePanel />" not in content:
        replace_once(
            path,
            "      <LivePaperPanel />\n",
            "      <LivePaperPanel />\n      <LiveIntelligencePanel />\n",
            "Render live intelligence in Data Hub",
        )


def patch_timestamps() -> None:
    path = ROOT / "apps/dashboard/src/LiveRecorderPanel.tsx"
    replace_once(
        path,
        "const timeText = (value: string | null) => value ? new Date(value).toLocaleString() : '—'",
        "const timeText = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : '—'",
        "Render explicitly UTC recorder and bar timestamps",
    )


def patch_versions() -> None:
    main = ROOT / "apps/api/app/main.py"
    content = main.read_text(encoding="utf-8")
    if 'version="1.8.0"' not in content:
        content = content.replace('version="1.3.0"', 'version="1.8.0"')
    if '"release": "1.8.0"' not in content:
        content = content.replace('"release": "1.3.0"', '"release": "1.8.0"')
    content = content.replace(
        "MT5 broker timestamp conversion is explicitly configurable; real execution remains hard-disabled.",
        "MT5 broker timestamp conversion is explicitly configurable; the local MT5 tick recorder, quote-derived bars and read-only research intelligence are available; real execution remains hard-disabled.",
    )
    if 'version="1.8.0"' not in content or '"release": "1.8.0"' not in content:
        raise RuntimeError("Could not advance API release metadata to 1.8.0")
    write_text(main, content)

    project = ROOT / "pyproject.toml"
    content = project.read_text(encoding="utf-8")
    if 'version = "1.8.0"' not in content:
        content = content.replace('version = "1.3.0"', 'version = "1.8.0"')
    if 'version = "1.8.0"' not in content:
        raise RuntimeError("Could not advance pyproject version to 1.8.0")
    write_text(project, content)

    readme = ROOT / "README.md"
    if readme.exists():
        readme_text = readme.read_text(encoding="utf-8")
        readme_text = re.sub(r"(?m)^\*\*Release:\*\* Build .*?$", "**Release:** Build 1.8.0 — Live Forex Research Intelligence", readme_text, count=1)
        write_text(readme, readme_text)
        append_once(readme, MARKER, """Nexora Builds 1.4.0–1.8.0 repair the Live · Paper dashboard workflow, connect the paper simulator to the active MT5 broker source with an explicit fresh-quote readiness check, and add read-only live features, regime heuristics, multi-strategy research candidates and transparent candidate ranking. Strategy candidates are not orders and do not automatically control paper positions. See `docs/BUILD_1.4_TO_1.8.0_INVENTORY.txt`.""")

    api_readme = ROOT / "apps/api/README.md"
    append_once(api_readme, MARKER, """Builds 1.4.0–1.8.0 add `GET /api/live-market/paper/readiness` and `GET /api/live-market/intelligence/snapshot`. The latter uses only completed bars recorded from the active MT5 quote source. Paper entries/exits are restricted to the currently connected provider/broker identity. Feature, regime and strategy endpoints are read-only; strategy candidates do not submit paper orders. Real broker execution remains hard-disabled.""")

    for relative, heading, body in [
        ("docs/ARCHITECTURE.md", "Live quote research pipeline", "The live research path is source-scoped: MT5 tick-history polling → append-only valid quote ticks → completed midpoint/bid/ask bars → read-only features → deterministic regime labels → strategy candidates → heuristic ranking. The research path has no order dependency and cannot create paper fills."),
        ("docs/IMPLEMENTATION_STATUS.md", "Builds 1.4.0–1.8.0", "Implemented: live-paper UI/adapter wiring, active-source paper readiness/guards, completed-bar feature calculations, rule-based regimes, three research-only strategies and cross-pair ranking. Still not implemented: automatic paper strategy execution, live broker order routing, calibrated ML probabilities, validated profitable strategies, guaranteed-lossless streaming, and full portfolio-level risk allocation."),
        ("docs/SAFETY_AND_LIMITS.md", "Live paper and research intelligence", "New paper entry/exit fills require the active MT5 adapter and the same provider/broker source. The intelligence panel is read-only; its candidate signals are never routed into the paper simulator. MT5 polling is not guaranteed lossless. `LIVE_TRADING_ENABLED` remains false and no broker order API is called."),
    ]:
        doc = ROOT / relative
        append_once(doc, MARKER, f"## {heading}\n\n{body}")


def patch_master_handoff() -> None:
    path = ROOT / "Everything about project/Everythign about Project.txt"
    content = path.read_text(encoding="utf-8")
    content = re.sub(r"(?m)^Version: 1\.3\.0$", "Version: 1.8.0", content, count=1)
    content = re.sub(
        r"(?m)^Status: Builds 1\.0\.0.*$",
        "Status: Builds 1.0.0–1.0.1 provide the read-only MT5 quote bridge. Builds 1.1.0–1.3.0 add manual continuous tick polling, completed quote bars and manual paper-only fills. Builds 1.4.0–1.8.0 connect the Live · Paper dashboard to active MT5 readiness, require the active broker source for each new fill/close, and add live completed-bar features, deterministic market-regime labels, research-only strategy candidates and transparent opportunity ranking. Real broker execution remains hard-disabled.",
        content,
        count=1,
    )
    if MARKER not in content:
        inventory = (ROOT / "docs/BUILD_1.4_TO_1.8.0_INVENTORY.txt").read_text(encoding="utf-8")
        append = """

BUILDS 1.4.0–1.8.0 — LIVE FEED INTEGRATION AND RESEARCH INTELLIGENCE
===================================================================

Build 1.4.0 repairs the stale Live · Paper mode blocker in the main dashboard.
It now displays the existing MT5 connect controls, tick recorder, paper fill
panel and research panel in the live-paper workspace. A readiness endpoint
reports whether a newly requested paper fill has a valid, fresh quote from
the currently connected MT5 provider/broker. New entry and exit fills require
an active MT5 adapter; closes must use the same active broker identity that
opened the position. An idempotent retry of an already recorded fill can
still return its prior result without creating a new fill.

Build 1.5.0 derives EMA20/50, Wilder RSI14, ATR14, 1/5/20-bar returns,
20-bar realised volatility, directional efficiency and spread metrics from
completed quote bars sourced from the active broker stream. A minimum of 50
valid completed bars is required before feature status is READY.

Build 1.6.0 adds transparent rule-based regime labels: trending up/down,
ranging, high volatility, transitional and insufficient data. These are
interpretable heuristics, not trained or probabilistic classifications.

Build 1.7.0 adds three research candidate families: trend continuation,
range mean reversion and prior-20-bar breakout. Candidate generation is
source- and freshness-gated. The current completed bar is excluded from the
breakout reference range. Candidates are research records only and are not
connected to paper order creation or position closing.

Build 1.8.0 ranks eligible candidates from all seven configured Forex pairs
and the selected timeframe by a deterministic rule-strength heuristic.
That score is not an expected return, win probability, risk-adjusted return
or profitability estimate. A no-candidate outcome is valid.

No broker order route was added. LIVE_TRADING_ENABLED remains hard-disabled.
No strategy is auto-executed into paper. The current feed is a broker-specific
MT5 quote stream polled through bounded tick-history calls; it is not an
exchange-grade guaranteed-lossless streaming feed or a consolidated global
Forex feed. The current synthetic demo OHLC archive is not used as a source
for the live-intelligence panel.

User-machine validation still required: connect the MT5 terminal, start the
recorder, verify readiness and fresh bid/ask, execute one simulated entry and
close using the same broker, inspect audit fills, and run the full local
backend test suite plus dashboard production build.
"""
        content = content.rstrip() + "\n\n" + MARKER + "\n\n" + append.strip() + "\n\n" + inventory.strip() + "\n"
    write_text(path, content)


def patch_inventory() -> None:
    path = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    appendix = (ROOT / "docs/BUILD_1.4_TO_1.8.0_INVENTORY.txt").read_text(encoding="utf-8")
    append_once(path, MARKER, appendix)



def recalculate_inventory_counts() -> None:
    """Write exact file and named-definition totals from the applied project tree."""
    excluded = {".git", ".venv", ".data", "node_modules", "__pycache__", ".pytest_cache", "dist", "build"}
    allowed_suffixes = {".py", ".tsx", ".ts", ".css", ".json", ".md", ".txt", ".ps1", ".toml", ".yml", ".yaml", ".csv", ".html"}
    files: list[Path] = []
    for current, dirs, names in os.walk(ROOT):
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in names:
            path = Path(current) / name
            if name == ".env" or name.endswith((".sqlite", ".sqlite3", ".db", ".pyc")):
                continue
            if path.suffix.lower() in allowed_suffixes:
                files.append(path)

    python_files = [path for path in files if path.suffix.lower() == ".py"]
    python_definitions = 0
    for path in python_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        python_definitions += sum(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(tree)
        )

    tsx_files = [path for path in files if path.suffix.lower() in {".ts", ".tsx"}]
    ts_definitions: set[tuple[str, str]] = set()
    function_pattern = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(")
    arrow_pattern = re.compile(r"\b(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^;]*?\)|[A-Za-z_$][\w$]*)\s*=>", re.S)
    for path in tsx_files:
        body = path.read_text(encoding="utf-8")
        for match in function_pattern.finditer(body):
            ts_definitions.add((str(path.relative_to(ROOT)), match.group(1)))
        for match in arrow_pattern.finditer(body):
            ts_definitions.add((str(path.relative_to(ROOT)), match.group(1)))

    report = (
        "PROJECT-WIDE INVENTORY TOTALS — REGENERATED BY BUILD 1.8.0 APPLY SCRIPT\n"
        "----------------------------------------------------------------------\n"
        f"Project code/documentation files scanned (runtime data, environments, caches and build output excluded): {len(files)}\n"
        f"Python source files scanned: {len(python_files)}\n"
        f"Python named function/method definitions (including nested/test/tooling definitions): {python_definitions}\n"
        f"TypeScript/TSX files scanned: {len(tsx_files)}\n"
        f"TypeScript/TSX named function/component declarations (function + named arrow declarations): {len(ts_definitions)}\n"
        "Scan roots: the complete project folder, excluding .git, .venv, .data, node_modules, caches, dist and build.\n"
    )
    count_marker = "NEXORA_BUILD_1_8_0_RECALCULATED_COUNTS"
    append_once(ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md", count_marker, report)
    append_once(ROOT / "Everything about project/Everythign about Project.txt", count_marker, report)
    print(report)

def validate() -> None:
    missing = [name for name in REQUIRED if not (ROOT / name).is_file()]
    if missing:
        raise RuntimeError("Missing release overlay files:\n- " + "\n- ".join(missing))
    if not (ROOT / "apps/api/app/services/live_paper.py").is_file():
        raise RuntimeError("Existing live_paper.py was not found")
    if not (ROOT / "Everything about project/Everythign about Project.txt").is_file():
        raise RuntimeError("The authoritative master handoff TXT was not found")


def main() -> int:
    validate()
    patch_live_paper_service()
    patch_dashboard_app()
    patch_data_hub()
    patch_timestamps()
    patch_versions()
    patch_master_handoff()
    patch_inventory()
    recalculate_inventory_counts()

    # Compile all newly delivered Python files and the patched service/main modules.
    compile_targets = [
        ROOT / "apps/api/app/api/live_research.py",
        ROOT / "apps/api/app/services/live_intelligence.py",
        ROOT / "apps/api/app/services/live_paper.py",
        ROOT / "apps/api/app/main.py",
        ROOT / "tests/test_live_intelligence.py",
    ]
    for target in compile_targets:
        ast.parse(target.read_text(encoding="utf-8"), filename=str(target))

    app = (ROOT / "apps/dashboard/src/App.tsx").read_text(encoding="utf-8")
    if "No live market-data adapter is connected in this build" in app:
        raise RuntimeError("Obsolete Live · Paper warning remains in App.tsx")
    if "<LiveIntelligencePanel />" not in app or "<LivePaperPanel />" not in app:
        raise RuntimeError("Live-paper workflow panels did not wire correctly")
    paper = (ROOT / "apps/api/app/services/live_paper.py").read_text(encoding="utf-8")
    if "The MT5 live market-data adapter is disconnected" not in paper:
        raise RuntimeError("Live paper source guard is missing")
    if "order_send" in paper or "LIVE_TRADING_ENABLED = True" in paper:
        raise RuntimeError("Unexpected broker execution capability detected")

    print("Nexora Builds 1.4.0–1.8.0 overlay applied successfully.")
    print("Updated the Live · Paper dashboard, live quote readiness, paper source guards, research engine and master handoff.")
    print("Next: .\\scripts\\run-tests.ps1")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BUILD APPLY FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
