from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "NEXORA_BUILD_1_1_0_TO_1_3_0_LIVE_RESEARCH_STACK"
REQUIRED = [
    "apps/api/app/providers/mt5_live.py",
    "apps/api/app/services/live_market_data.py",
    "apps/api/app/services/live_tick_recorder.py",
    "apps/api/app/services/live_tick_bars.py",
    "apps/api/app/services/live_paper.py",
    "apps/api/app/api/live_research.py",
    "apps/dashboard/src/LiveRecorderPanel.tsx",
    "apps/dashboard/src/LivePaperPanel.tsx",
    "tests/test_live_research.py",
    "docs/BUILD_1.1.0_HANDOFF.txt",
    "docs/BUILD_1.2.0_HANDOFF.txt",
    "docs/BUILD_1.3.0_HANDOFF.txt",
    "docs/BUILD_1.1_TO_1.3.0_INVENTORY.txt",
    "docs/PROVIDER_SETUP_BUILDS_1.1_TO_1.3.md",
    "README-BUILDS-1.1-1.3.0-APPLY.txt",
    "docs/VALIDATION_NOTES_BUILDS_1.1_TO_1.3.0.txt",
]


def write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")


def replace_once(path: Path, old: str, new: str) -> bool:
    content = path.read_text(encoding="utf-8")
    if new in content:
        return False
    count = content.count(old)
    if count != 1:
        raise RuntimeError(
            f"Expected exactly one patch anchor in {path.relative_to(ROOT)}; found {count}."
        )
    write_text(path, content.replace(old, new, 1))
    return True


def append_once(path: Path, marker: str, block: str) -> bool:
    content = path.read_text(encoding="utf-8")
    if marker in content:
        return False
    write_text(path, content.rstrip() + "\n\n" + block.strip() + "\n")
    return True


def patch_config() -> None:
    path = ROOT / "apps/api/app/core/config.py"
    content = path.read_text(encoding="utf-8")
    if MARKER in content:
        return
    block = f'''

# {MARKER}
try:
    MT5_TICK_POLL_INTERVAL_SECONDS = float(os.getenv("NEXORA_MT5_TICK_POLL_INTERVAL_SECONDS", "1.0"))
except (TypeError, ValueError, OverflowError) as exc:
    raise ValueError("NEXORA_MT5_TICK_POLL_INTERVAL_SECONDS must be between 0.25 and 10") from exc
if not math.isfinite(MT5_TICK_POLL_INTERVAL_SECONDS) or not 0.25 <= MT5_TICK_POLL_INTERVAL_SECONDS <= 10:
    raise ValueError("NEXORA_MT5_TICK_POLL_INTERVAL_SECONDS must be between 0.25 and 10")
try:
    MT5_TICK_BATCH_SIZE = int(os.getenv("NEXORA_MT5_TICK_BATCH_SIZE", "1000"))
    MT5_TICK_OVERLAP_MS = int(os.getenv("NEXORA_MT5_TICK_OVERLAP_MS", "1000"))
    MT5_TICK_BOOTSTRAP_SECONDS = int(os.getenv("NEXORA_MT5_TICK_BOOTSTRAP_SECONDS", "5"))
except (TypeError, ValueError, OverflowError) as exc:
    raise ValueError("MT5 tick recorder integer settings are invalid") from exc
if not 1 <= MT5_TICK_BATCH_SIZE <= 5000:
    raise ValueError("NEXORA_MT5_TICK_BATCH_SIZE must be between 1 and 5000")
if not 0 <= MT5_TICK_OVERLAP_MS <= 10000:
    raise ValueError("NEXORA_MT5_TICK_OVERLAP_MS must be between 0 and 10000")
if not 1 <= MT5_TICK_BOOTSTRAP_SECONDS <= 60:
    raise ValueError("NEXORA_MT5_TICK_BOOTSTRAP_SECONDS must be between 1 and 60")
'''
    write_text(path, content.rstrip() + block)


def patch_main() -> None:
    path = ROOT / "apps/api/app/main.py"
    content = path.read_text(encoding="utf-8")
    if "from .api.live_research import router as live_research_router" not in content:
        replace_once(
            path,
            "from .api.live_market import router as live_market_router\n",
            "from .api.live_market import router as live_market_router\nfrom .api.live_research import router as live_research_router\n",
        )
    if "app.include_router(live_research_router)" not in path.read_text(encoding="utf-8"):
        replace_once(path, "app.include_router(live_market_router)\n", "app.include_router(live_market_router)\napp.include_router(live_research_router)\n")
    content = path.read_text(encoding="utf-8")
    new_lifespan = '''@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        yield
    finally:
        # Stop polling and release the Python bridge cleanly on API shutdown.
        from .services.live_market_data import live_market_service
        live_market_service.disconnect()
'''
    old_lifespan = '''@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
'''
    intermediate_lifespan = '''@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        yield
    finally:
        from .services.live_tick_recorder import live_tick_recorder
        live_tick_recorder.stop()
'''
    if new_lifespan not in content:
        if old_lifespan in content:
            replace_once(path, old_lifespan, new_lifespan)
        elif intermediate_lifespan in content:
            replace_once(path, intermediate_lifespan, new_lifespan)
        else:
            raise RuntimeError("Could not locate a known API lifespan shutdown block")
    path.write_text(path.read_text(encoding="utf-8").replace('version="1.0.1"', 'version="1.3.0"').replace('"release": "1.0.1"', '"release": "1.3.0"'), encoding="utf-8", newline="\n")


def patch_dashboard() -> None:
    path = ROOT / "apps/dashboard/src/DataHub.tsx"
    content = path.read_text(encoding="utf-8")
    if "import LiveRecorderPanel from './LiveRecorderPanel'" not in content:
        replace_once(path, "import LiveMarketPanel from './LiveMarketPanel'\n", "import LiveMarketPanel from './LiveMarketPanel'\nimport LiveRecorderPanel from './LiveRecorderPanel'\nimport LivePaperPanel from './LivePaperPanel'\n")
    if "<LiveRecorderPanel />" not in path.read_text(encoding="utf-8"):
        replace_once(path, "      <LiveMarketPanel />\n", "      <LiveMarketPanel />\n      <LiveRecorderPanel />\n      <LivePaperPanel />\n")
    content = path.read_text(encoding="utf-8")
    content = content.replace("FOREX DATA INTELLIGENCE / BUILD 1.0.0", "FOREX DATA INTELLIGENCE / BUILD 1.3.0")
    path.write_text(content, encoding="utf-8", newline="\n")


def patch_metadata() -> None:
    env_example = ROOT / ".env.example"
    append_once(env_example, MARKER, f'''# {MARKER}
# Recorder is manually started from Data Hub; it does not auto-start with Nexora.
NEXORA_MT5_TICK_POLL_INTERVAL_SECONDS=1.0
NEXORA_MT5_TICK_BATCH_SIZE=1000
NEXORA_MT5_TICK_OVERLAP_MS=1000
NEXORA_MT5_TICK_BOOTSTRAP_SECONDS=5''')

    version_file = ROOT / "pyproject.toml"
    content = version_file.read_text(encoding="utf-8")
    updated = re.sub(r'(?m)^version = "1\.0\.1"$', 'version = "1.3.0"', content, count=1)
    if updated == content and 'version = "1.3.0"' not in content:
        raise RuntimeError("Could not locate pyproject.toml version 1.0.1 anchor")
    write_text(version_file, updated)

    readme = ROOT / "README.md"
    content = readme.read_text(encoding="utf-8")
    content = re.sub(r'(?m)^\*\*Release:\*\* Build .*$', '**Release:** Build 1.3.0 — Live Forex Research Stack', content, count=1)
    write_text(readme, content)
    append_once(readme, MARKER, f'''{MARKER}

## Builds 1.1.0–1.3.0 — live research stack

Nexora adds manually controlled MT5 tick-history polling, completed UTC quote-derived
bars, and explicit-parameter simulated paper fills. The recorder is off until started
from Data Hub. No broker orders are sent; `LIVE_TRADING_ENABLED` remains hard-disabled.
See `docs/BUILD_1.1.0_HANDOFF.txt`, `docs/BUILD_1.2.0_HANDOFF.txt`,
`docs/BUILD_1.3.0_HANDOFF.txt` and `docs/BUILD_1.1_TO_1.3.0_INVENTORY.txt`.''')

    api_readme = ROOT / "apps/api/README.md"
    append_once(api_readme, MARKER, f'''{MARKER}

Builds 1.1.0–1.3.0 add manually controlled MT5 tick-history polling, completed
quote-derived bars, and explicit-parameter paper-only fills. Routes are under
`/api/live-market`. No broker order route or live execution capability exists.''')

    for relative, title in [
        ("docs/ARCHITECTURE.md", "## Builds 1.1.0–1.3.0 — live research layers"),
        ("docs/IMPLEMENTATION_STATUS.md", "## Builds 1.1.0–1.3.0 — live research layers"),
    ]:
        path = ROOT / relative
        append_once(path, MARKER, f'''{MARKER}

{title}

- Build 1.1.0: manually started/stopped, bounded MT5 quote-tick history polling; append-only raw/source and normalized timestamp retention; per-symbol watermarks, overlap deduplication, heartbeat and per-symbol errors.
- Build 1.2.0: completed UTC-aligned quote-derived OHLC bars at 1m, 5m, 15m and 1h; midpoint OHLC plus retained bid/ask OHLC; late-tick corrections are new revisions, not in-place changes.
- Build 1.3.0: explicitly parameterized simulated market fills using bid/ask, user-supplied slippage and commission, idempotency keys, paper positions and append-only fill events. P&L is in quote currency.
- The recorder does not auto-start. The terminal must be connected. `LIVE_TRADING_ENABLED` remains hard-disabled. The MT5 polling interface is not claimed to be a guaranteed lossless or exchange-grade streaming feed.''')

    inventory = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    appendix = (ROOT / "docs/BUILD_1.1_TO_1.3.0_INVENTORY.txt").read_text(encoding="utf-8")
    append_once(inventory, MARKER, f"{MARKER}\n\n{appendix.strip()}")


def patch_master() -> None:
    path = ROOT / "Everything about project/Everythign about Project.txt"
    content = path.read_text(encoding="utf-8")
    content = re.sub(r"(?m)^Version: .*?$", "Version: 1.3.0", content, count=1)
    content = re.sub(
        r"(?m)^Status:.*$",
        "Status: Builds 1.0.0–1.0.1 provide an optional read-only MT5 quote bridge with explicit timestamp normalization. Builds 1.1.0–1.3.0 add manual continuous tick-history polling, completed quote-derived bars and explicit-parameter paper-only fills. Real order execution remains hard-disabled.",
        content,
        count=1,
    )
    if MARKER not in content:
        block = (ROOT / "docs/BUILD_1.1_TO_1.3.0_INVENTORY.txt").read_text(encoding="utf-8")
        release_notes = '''

BUILD 1.1.0–1.3.0 — LIVE RESEARCH STACK
======================================

Build 1.1.0 adds a user-controlled MT5 tick-history poller. It fetches bounded
batches through MetaTrader5 copy_ticks_from, uses an overlapping per-symbol
UTC cursor, hashes rows for retry-safe deduplication, and persists raw source
timestamps alongside corrected UTC event times. The recorder is not started
on application boot and must be explicitly started in Data Hub. MT5 history
availability and polling cannot guarantee every event is received.

Build 1.2.0 derives completed UTC-aligned 1m, 5m, 15m and 1h candles from
valid bid/ask quote ticks. Main OHLC is midpoint; separate bid/ask OHLC and
tick count are retained. Late data creates a new revision. No empty candles
are synthesized for quiet periods.

Build 1.3.0 adds simulated-only market fills using latest fresh recorded
quotes: LONG entry at ask, SHORT entry at bid, LONG exit at bid and SHORT
exit at ask, with explicit user-supplied slippage and commission. Quantity is
base-currency units; P&L is quote currency. Idempotency keys prevent duplicate
fills after retries. This simulator does not model margin, financing, partial
fills, queue position, liquidity impact or broker execution.

No broker order or position API was added. LIVE_TRADING_ENABLED remains
hard-disabled. The project must pass the user's full local tests and Vite
production build, and the live recorder must be tested with their terminal
before the release is considered validated on their machine.
'''
        content = (content.rstrip() + "\n\n" + MARKER + "\n" + release_notes
                   + "\n\n" + block.strip() + "\n")
    write_text(path, content)


def validate_layout() -> None:
    targets = [
        ".env.example", "README.md", "pyproject.toml", "apps/api/README.md",
        "apps/api/app/core/config.py", "apps/api/app/main.py",
        "apps/dashboard/src/DataHub.tsx", "docs/ARCHITECTURE.md",
        "docs/IMPLEMENTATION_STATUS.md", "docs/FILE_AND_FUNCTION_INVENTORY.md",
        "Everything about project/Everythign about Project.txt",
    ]
    missing = [item for item in targets if not (ROOT / item).is_file()]
    if missing:
        raise RuntimeError("Missing expected project files:\n- " + "\n- ".join(missing))


def main() -> int:
    missing = [name for name in REQUIRED if not (ROOT / name).is_file()]
    if missing:
        print("Missing release files:\n- " + "\n- ".join(missing), file=sys.stderr)
        return 2
    try:
        validate_layout()
        patch_config()
        patch_main()
        patch_dashboard()
        patch_metadata()
        patch_master()
        compile_targets = [
            "apps/api/app/core/config.py",
            "apps/api/app/main.py",
            "apps/api/app/providers/mt5_live.py",
            "apps/api/app/services/live_market_data.py",
            "apps/api/app/services/live_tick_recorder.py",
            "apps/api/app/services/live_tick_bars.py",
            "apps/api/app/services/live_paper.py",
            "apps/api/app/api/live_research.py",
            "scripts/apply-build-1.3.0.py",
            "tests/test_live_research.py",
        ]
        for name in compile_targets:
            source = (ROOT / name).read_text(encoding="utf-8")
            compile(source, name, "exec")
        # Ensure new router/panels are wired exactly once.
        main_source = (ROOT / "apps/api/app/main.py").read_text(encoding="utf-8")
        hub_source = (ROOT / "apps/dashboard/src/DataHub.tsx").read_text(encoding="utf-8")
        if main_source.count("app.include_router(live_research_router)") != 1:
            raise RuntimeError("Live research API router is not wired exactly once")
        if hub_source.count("<LiveRecorderPanel />") != 1 or hub_source.count("<LivePaperPanel />") != 1:
            raise RuntimeError("Live research dashboard panels are not wired exactly once")
    except Exception as exc:
        print(f"Nexora Build 1.1.0–1.3.0 updater stopped: {exc}", file=sys.stderr)
        print("No Git commit or push was attempted. Review the error before retrying.", file=sys.stderr)
        return 3
    print("Nexora Build 1.1.0–1.3.0 overlay applied successfully.")
    print("Added manual MT5 tick-history recording, completed quote-derived bars and simulated-only paper fills.")
    print("Updated API/dashboard wiring, configuration, README, architecture, status, inventory and master handoff.")
    print("No .env, .data database, historical archives, or credentials were modified by this updater.")
    print("Recorder is manual-start only. Real order execution remains hard-disabled.")
    print("Next: run full pytest and dashboard build, then validate tick recording with MT5.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
