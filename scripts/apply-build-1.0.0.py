from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE"
REQUIRED = [
    "apps/api/app/providers/mt5_live.py",
    "apps/api/app/services/live_market_data.py",
    "apps/api/app/api/live_market.py",
    "apps/dashboard/src/LiveMarketPanel.tsx",
    "tests/test_live_market_data.py",
    "requirements-mt5.txt",
    "docs/BUILD_1.0.0_HANDOFF.txt",
    "docs/BUILD_1.0.0_INVENTORY_APPENDIX.md",
    "docs/PROVIDER_SETUP_BUILD_1.0.0.md",
]
SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]


def write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")


def patch_once(path: Path, old: str, new: str, marker: str | None = None) -> bool:
    content = path.read_text(encoding="utf-8")
    if marker and marker in content:
        return False
    count = content.count(old)
    if count != 1:
        raise RuntimeError(
            f"Expected exactly one update anchor in {path.relative_to(ROOT)}; found {count}. "
            "No broad replacement was attempted."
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
    marker = "# " + MARKER
    if marker in path.read_text(encoding="utf-8"):
        return
    symbol_map_lines = "\n".join(
        f'    "{symbol}": os.getenv("NEXORA_MT5_SYMBOL_{symbol}", "{symbol}").strip() or "{symbol}",'
        for symbol in SYMBOLS
    )
    block = f"""

{marker}
MT5_LIVE_DATA_ENABLED = os.getenv("NEXORA_MT5_LIVE_DATA_ENABLED", "false").lower() == "true"
MT5_DATA_TERMS_CONFIRMED = os.getenv("NEXORA_MT5_DATA_TERMS_CONFIRMED", "false").lower() == "true"
MT5_TERMINAL_PATH = os.getenv("NEXORA_MT5_TERMINAL_PATH", "").strip()
MT5_MAX_QUOTE_AGE_SECONDS = max(1, int(os.getenv("NEXORA_MT5_MAX_QUOTE_AGE_SECONDS", "60")))
MT5_SYMBOL_MAP = {{
{symbol_map_lines}
}}
"""
    write_text(path, path.read_text(encoding="utf-8").rstrip() + block)


def patch_main() -> None:
    path = ROOT / "apps/api/app/main.py"
    content = path.read_text(encoding="utf-8")
    if "from .api.live_market import router as live_market_router" not in content:
        patch_once(
            path,
            "from .api.news_macro import router as news_macro_router\n",
            "from .api.news_macro import router as news_macro_router\nfrom .api.live_market import router as live_market_router\n",
        )
    content = path.read_text(encoding="utf-8")
    if "app.include_router(live_market_router)" not in content:
        patch_once(path, "app.include_router(news_macro_router)\n", "app.include_router(news_macro_router)\napp.include_router(live_market_router)\n")
    content = path.read_text(encoding="utf-8")
    if 'version="1.0.0"' not in content:
        patch_once(path, 'version="0.9.0"', 'version="1.0.0"')
    content = path.read_text(encoding="utf-8")
    if '"release": "1.0.0"' not in content:
        patch_once(path, '"release": "0.9.0"', '"release": "1.0.0"')
    old = '"point-in-time facts/bars, historical news and macro intelligence, chronological multi-agent replay and paper-only research. "\n        "Live broker feeds and real execution remain disabled."'
    new = '"point-in-time facts/bars, historical news and macro intelligence, and read-only MT5 quote snapshots. "\n        "The optional MT5 adapter is disabled by default; real execution remains hard-disabled."'
    content = path.read_text(encoding="utf-8")
    if new not in content:
        patch_once(path, old, new)


def patch_dashboard() -> None:
    path = ROOT / "apps/dashboard/src/DataHub.tsx"
    content = path.read_text(encoding="utf-8")
    if "import LiveMarketPanel from './LiveMarketPanel'" not in content:
        patch_once(path, "import NewsMacroPanel from './NewsMacroPanel'\n", "import NewsMacroPanel from './NewsMacroPanel'\nimport LiveMarketPanel from './LiveMarketPanel'\n")
    content = path.read_text(encoding="utf-8")
    if "<LiveMarketPanel />" not in content:
        patch_once(path, "      <NewsMacroPanel />\n", "      <NewsMacroPanel />\n      <LiveMarketPanel />\n")
    content = path.read_text(encoding="utf-8")
    if "FOREX DATA INTELLIGENCE / BUILD 1.0.0" not in content:
        patch_once(path, "FOREX DATA INTELLIGENCE / BUILD 0.9.0", "FOREX DATA INTELLIGENCE / BUILD 1.0.0")


def patch_env_example() -> None:
    path = ROOT / ".env.example"
    marker = "# Build 1.0.0 optional MT5 read-only quote bridge"
    content = path.read_text(encoding="utf-8")
    if marker in content:
        return
    symbol_map_lines = "\n".join(
        f"NEXORA_MT5_SYMBOL_{symbol}={symbol}" for symbol in SYMBOLS
    )
    block = f"""

{marker}
NEXORA_MT5_LIVE_DATA_ENABLED=false
NEXORA_MT5_DATA_TERMS_CONFIRMED=false
NEXORA_MT5_TERMINAL_PATH=
NEXORA_MT5_MAX_QUOTE_AGE_SECONDS=60
{symbol_map_lines}\n"""
    write_text(path, content.rstrip() + block)


def patch_provider_matrix() -> None:
    path = ROOT / "data/providers/forex-provider-matrix.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    item = next((x for x in data.get("providers", []) if x.get("provider_id") == "mt5_broker_feed"), None)
    if item is None:
        raise RuntimeError("mt5_broker_feed entry was not found in provider matrix")
    item["status"] = "IMPLEMENTED_OPTIONAL_READ_ONLY_ADAPTER_DISABLED_BY_DEFAULT"
    item["data_types"] = ["last_tick_bid_ask_snapshots", "terminal_symbol_metadata"]
    item["notes"] = (
        "Optional local MT5 terminal bridge for explicit read-only latest-quote snapshots. "
        "Disabled by default; broker-specific and not consolidated. No continuous tick recorder, "
        "live bars, strategy feed or order execution in Build 1.0.0."
    )
    data["live_real_execution_enabled"] = False
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def patch_project_docs() -> None:
    status = ROOT / "docs/IMPLEMENTATION_STATUS.md"
    content = status.read_text(encoding="utf-8")
    if content.startswith("# Nexora implementation status — Build 0.9.0"):
        patch_once(status, "# Nexora implementation status — Build 0.9.0", "# Nexora implementation status — Build 1.0.0")
    old_limit = "- Live MT5 feed, external news/economic calendar connectors, live paper feed and real execution remain unimplemented."
    new_limit = (
        "- Build 1.0.0 adds an optional, disabled-by-default MT5 read-only latest-quote snapshot adapter. "
        "It is not a continuous tick feed, does not build live bars or change strategy inputs, and is not a global consolidated Forex quote. "
        "Live paper execution and real execution remain unimplemented/disabled."
    )
    content = status.read_text(encoding="utf-8")
    if old_limit in content:
        patch_once(status, old_limit, new_limit)
    block = (ROOT / "docs/BUILD_1.0.0_HANDOFF.txt").read_text(encoding="utf-8")
    append_once(status, MARKER, f"{MARKER}\n\n## Build 1.0.0 — read-only MT5 quote bridge\n\n{block}")

    architecture = ROOT / "docs/ARCHITECTURE.md"
    content = architecture.read_text(encoding="utf-8")
    if content.startswith("# Nexora Forex architecture — Build 0.8.0"):
        patch_once(architecture, "# Nexora Forex architecture — Build 0.8.0", "# Nexora Forex architecture — Build 1.0.0")
    append_once(
        architecture,
        MARKER,
        """NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE

## Build 1.0.0 — live quote boundary

The optional MT5 provider connects to the user's locally installed terminal and reads broker-specific latest bid/ask snapshots. The adapter is disabled by default, lazily imports its Windows-only dependency, and uses the terminal's current session without passing account credentials. Each snapshot preserves broker/provider identity, MT5 symbol mapping, source event time and Nexora observation time. Snapshots are append-only and do not receive a fabricated public-availability timestamp.

This is a manual snapshot bridge, not a continuous stream. It does not populate the PIT bar archive, build live candles, feed strategies or expose order functions. Historical Dukascopy S3 files remain a distinct historical source; provider quotes are never blended into a synthetic consolidated Forex tape. Real execution remains hard-disabled.""",
    )

    inventory = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    appendix = (ROOT / "docs/BUILD_1.0.0_INVENTORY_APPENDIX.md").read_text(encoding="utf-8")
    append_once(inventory, MARKER, f"{MARKER}\n\n{appendix}")

    readme = ROOT / "README.md"
    append_once(
        readme,
        MARKER,
        """NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE

## Build 1.0.0 — optional MT5 quote snapshots

Nexora now includes an optional, disabled-by-default, read-only MetaTrader 5 terminal bridge for explicit latest bid/ask snapshots. Install it only on Windows with `requirements-mt5.txt` after reviewing your provider's terms. It stores append-only broker-attributed snapshots; it is not a continuous tick recorder, strategy feed or order-execution connection. See `docs/BUILD_1.0.0_HANDOFF.txt`.""",
    )

    api_readme = ROOT / "apps/api/README.md"
    append_once(
        api_readme,
        MARKER,
        """NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE

Build 1.0.0 adds optional read-only MT5 quote snapshot endpoints under `/api/live-market`. The MetaTrader5 Python wheel is an optional Windows-only dependency in `requirements-mt5.txt`; it is not required for offline tests.""",
    )


def patch_master_handoff() -> None:
    path = ROOT / "Everything about project/Everythign about Project.txt"
    content = path.read_text(encoding="utf-8")
    content = re.sub(r"(?m)^Version: 0\.8\.0$", "Version: 1.0.0", content, count=1)
    content = re.sub(
        r"(?m)^Status:.*$",
        "Status: Build 0.9.0 historical news/macro intelligence is merged. Build 1.0.0 adds an optional, disabled-by-default, read-only MT5 quote snapshot bridge. Continuous tick capture, live bar generation, strategy consumption and real execution remain unimplemented/disabled.",
        content,
        count=1,
    )
    update = f'''\n\n{MARKER}\n\n25. BUILD 0.9.0 COMPLETION AND BUILD 1.0.0 UPDATE\n======================================================================\n\nBuild 0.9.0 historical news/macro capability is merged into GitHub main.\nThe merged release includes GDELT recent/history metadata, FRED/ALFRED\nvintage-aware observations, timestamped calendar CSV import, a context-only\nnews/macro agent, and chronological replay availability fixes. Local Windows\nvalidation completed with 64 pytest tests passing and the Vite production\nbuild succeeding. GitHub Actions backend and dashboard checks passed on the\nBuild 0.9 pull request.\n\nBuild 1.0.0 adds an optional, disabled-by-default MT5 terminal adapter for\nread-only bid/ask quote snapshots across the seven Forex major pairs. It\nconnects to a locally installed MT5 terminal without passing account login\ncredentials, reads terminal metadata and latest quote ticks, validates spread\nand timestamp age, and stores append-only broker-attributed snapshots.\n\nImportant limitations: manual snapshot only; no continuous tick recorder,\nno live bar generation, no PIT bar conversion, no strategy input changes,\nno order/position APIs and no real execution. MT5 prices remain specific to\nthe connected broker and are not a consolidated global Forex feed.\n\nOptional setup: review provider data-use terms, install MT5 on Windows,\ninstall requirements-mt5.txt, sign in manually (demo account recommended),\nthen opt in using NEXORA_MT5_LIVE_DATA_ENABLED=true and\nNEXORA_MT5_DATA_TERMS_CONFIRMED=true in the local .env. Never put account\ncredentials in .env or source code.\n\nThe overlay updater also appends the Build 1.0.0 file/function inventory to\nthis master record while retaining all previous project history.\n'''
    if MARKER not in content:
        inventory_appendix = (ROOT / "docs/BUILD_1.0.0_INVENTORY_APPENDIX.md").read_text(encoding="utf-8")
        content = content.rstrip() + update + "\n\n" + inventory_appendix.strip() + "\n"
    write_text(path, content)


def validate_target_layout() -> None:
    targets = [
        ".env.example", "README.md", "pyproject.toml",
        "apps/api/README.md", "apps/api/app/core/config.py",
        "apps/api/app/main.py", "apps/dashboard/src/DataHub.tsx",
        "data/providers/forex-provider-matrix.json",
        "docs/IMPLEMENTATION_STATUS.md", "docs/ARCHITECTURE.md",
        "docs/FILE_AND_FUNCTION_INVENTORY.md",
        "Everything about project/Everythign about Project.txt",
    ]
    missing_targets = [name for name in targets if not (ROOT / name).is_file()]
    if missing_targets:
        raise RuntimeError(
            "Required project files are missing; no target files were modified:\n- "
            + "\n- ".join(missing_targets)
        )


def main() -> int:
    missing = [name for name in REQUIRED if not (ROOT / name).is_file()]
    if missing:
        print("Missing required overlay files:\n- " + "\n- ".join(missing), file=sys.stderr)
        return 2

    try:
        validate_target_layout()
        patch_config()
        patch_main()
        patch_dashboard()
        patch_env_example()
        patch_provider_matrix()

        project_version = ROOT / "pyproject.toml"
        content = project_version.read_text(encoding="utf-8")
        if 'version = "1.0.0"' not in content:
            match = re.search(r'(?m)^version = "[^"]+"$', content)
            if not match:
                raise RuntimeError("Could not find project version in pyproject.toml")
            write_text(project_version, content[:match.start()] + 'version = "1.0.0"' + content[match.end():])

        patch_project_docs()
        patch_master_handoff()

        compile_targets = [
            ROOT / "apps/api/app/providers/mt5_live.py",
            ROOT / "apps/api/app/services/live_market_data.py",
            ROOT / "apps/api/app/api/live_market.py",
            ROOT / "scripts/apply-build-1.0.0.py",
            ROOT / "tests/test_live_market_data.py",
        ]
        for path in compile_targets:
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except (SyntaxError, OSError) as exc:
                raise RuntimeError(
                    f"Python source validation failed for {path.relative_to(ROOT)}: {exc}"
                ) from exc
    except Exception as exc:
        print(f"Build 1.0.0 updater stopped: {exc}", file=sys.stderr)
        print("Review the message; no automatic Git commit or push was attempted.", file=sys.stderr)
        return 3

    print("Nexora Build 1.0.0 overlay applied successfully.")
    print("Added the optional MT5 read-only quote bridge and Data Hub controls.")
    print("Updated API release metadata, provider matrix, .env.example, docs, inventory and the existing master TXT.")
    print("The user's .env, .data database, historical archives, news facts and paper records were not modified.")
    print("No provider was connected, no network market-data request was made, and no order/position API was enabled.")
    print("Next: install the optional package only after reviewing provider terms and run the regression suite.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
