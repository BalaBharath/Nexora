from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION"
OFFSET_KEY = "NEXORA_MT5_SERVER_UTC_OFFSET_HOURS"

REQUIRED = [
    ".env.example",
    "pyproject.toml",
    "apps/api/app/core/config.py",
    "apps/api/app/main.py",
    "apps/api/app/providers/mt5_live.py",
    "apps/api/app/services/live_market_data.py",
    "apps/dashboard/src/LiveMarketPanel.tsx",
    "tests/test_live_market_data.py",
    "docs/BUILD_1.0.1_HANDOFF.txt",
    "docs/BUILD_1.0.1_INVENTORY_APPENDIX.md",
    "docs/PROVIDER_SETUP_BUILD_1.0.1.md",
    "README.md",
    "apps/api/README.md",
    "docs/IMPLEMENTATION_STATUS.md",
    "docs/ARCHITECTURE.md",
    "docs/FILE_AND_FUNCTION_INVENTORY.md",
    "Everything about project/Everythign about Project.txt",
]


def write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")


def append_once(path: Path, marker: str, block: str) -> bool:
    content = path.read_text(encoding="utf-8")
    if marker in content:
        return False
    write_text(path, content.rstrip() + "\n\n" + block.strip() + "\n")
    return True


def update_local_env() -> str:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return "No local .env file found; no local offset value was written."
    content = env_path.read_text(encoding="utf-8")
    matches = re.findall(rf"(?m)^\s*{OFFSET_KEY}\s*=\s*([^#\r\n]*)", content)
    if matches:
        value = matches[-1].strip().strip('"').strip("'")
        return f"Existing {OFFSET_KEY}={value} preserved unchanged."
    suffix = "" if content.endswith(("\n", "\r")) else "\n"
    write_text(env_path, content + suffix + "\n# Build 1.0.1 observed MetaQuotes-Demo server offset\n" + OFFSET_KEY + "=2\n")
    return f"Added {OFFSET_KEY}=2 to the existing local .env (only because it was absent)."


def update_docs() -> None:
    handoff = (ROOT / "docs/BUILD_1.0.1_HANDOFF.txt").read_text(encoding="utf-8")
    inventory = (ROOT / "docs/BUILD_1.0.1_INVENTORY_APPENDIX.md").read_text(encoding="utf-8")

    readme = ROOT / "README.md"
    readme_content = readme.read_text(encoding="utf-8")
    readme_content = readme_content.replace(
        "**Release:** Build 0.9.0 — Point-in-Time Intelligence & Historical Multi-Agent Replay",
        "**Release:** Build 1.0.1 — MT5 Server Timestamp Correction",
        1,
    )
    readme_content = readme_content.replace(
        "**Execution:** Research and historical decision replay only. Live broker feeds and real execution remain disabled.",
        "**Execution:** Research, paper and optional read-only broker quote snapshots; real order execution remains hard-disabled.",
        1,
    )
    write_text(readme, readme_content)
    append_once(
        readme,
        MARKER,
        f"""{MARKER}

## Build 1.0.1 — MT5 server timestamp correction

The read-only MT5 adapter now preserves the raw MT5 timestamp and applies the explicitly configured `NEXORA_MT5_SERVER_UTC_OFFSET_HOURS` before calculating UTC event time and quote age. The setting is broker/server-specific; it is not a universal MT5 default. Existing snapshots are preserved. See `docs/BUILD_1.0.1_HANDOFF.txt`.""",
    )

    status = ROOT / "docs/IMPLEMENTATION_STATUS.md"
    status_content = status.read_text(encoding="utf-8")
    status_content = re.sub(
        r"(?m)^# Nexora implementation status.*$",
        "# Nexora implementation status — Build 1.0.1",
        status_content,
        count=1,
    )
    write_text(status, status_content)
    append_once(status, MARKER, f"{MARKER}\n\n## Build 1.0.1 — MT5 server timestamp correction\n\n{handoff}")

    architecture = ROOT / "docs/ARCHITECTURE.md"
    architecture_content = architecture.read_text(encoding="utf-8")
    architecture_content = re.sub(
        r"(?m)^# Nexora Forex architecture.*$",
        "# Nexora Forex architecture — Build 1.0.1",
        architecture_content,
        count=1,
    )
    write_text(architecture, architecture_content)
    append_once(
        architecture,
        MARKER,
        """NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION

## Build 1.0.1 — MT5 timestamp normalization

The MT5 boundary retains the raw source timestamp (`source_event_ts_ms`) and the configured server UTC offset (`server_utc_offset_seconds`). Nexora derives `event_ts_ms` and `event_time` in UTC by subtracting the explicit server offset, then computes quote age from the corrected event timestamp. The offset is configuration, not automatic timezone discovery; verify it for every broker/server and revisit it when seasonal server time changes. Existing snapshot records are not rewritten.""",
    )

    inventory_path = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    append_once(inventory_path, MARKER, f"{MARKER}\n\n{inventory}")

    api_readme = ROOT / "apps/api/README.md"
    append_once(
        api_readme,
        MARKER,
        """NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION

Build 1.0.1 supports `NEXORA_MT5_SERVER_UTC_OFFSET_HOURS`. Raw MT5 tick timestamps are preserved as `source_event_ts_ms`; `event_ts_ms` and `event_time` are corrected UTC values used for quote freshness. SQLite migration is additive.""",
    )

    master_path = ROOT / "Everything about project/Everythign about Project.txt"
    if master_path.is_file():
        master = master_path.read_text(encoding="utf-8")
        master = re.sub(r"(?m)^Version: .*?$", "Version: 1.0.1", master, count=1)
        master = re.sub(
            r"(?m)^Status:.*$",
            "Status: Build 1.0.0 read-only MT5 quote snapshots are implemented. Build 1.0.1 adds explicit broker-server timestamp offset correction with raw timestamp provenance. Continuous tick capture, live bar generation, strategy consumption and real execution remain unimplemented/disabled.",
            master,
            count=1,
        )
        if MARKER not in master:
            master = master.rstrip() + "\n\n" + MARKER + "\n\n" + handoff.strip() + "\n\n" + inventory.strip() + "\n"
        write_text(master_path, master)
    else:
        raise RuntimeError(f"Master handoff was not found: {master_path.relative_to(ROOT)}")


def validate() -> None:
    missing = [item for item in REQUIRED if not (ROOT / item).is_file()]
    if missing:
        raise RuntimeError("Required Build 1.0.1 files are missing:\n- " + "\n- ".join(missing))
    checks = {
        ROOT / "apps/api/app/providers/mt5_live.py": "source_event_ts_ms",
        ROOT / "apps/api/app/services/live_market_data.py": "server_utc_offset_seconds",
        ROOT / "apps/api/app/core/config.py": "MT5_SERVER_UTC_OFFSET_HOURS",
        ROOT / "apps/api/app/main.py": '"release": "1.0.1"',
        ROOT / "pyproject.toml": 'version = "1.0.1"',
    }
    for path, token in checks.items():
        if token not in path.read_text(encoding="utf-8"):
            raise RuntimeError(f"Build 1.0.1 validation token is missing in {path.relative_to(ROOT)}: {token}")


def main() -> int:
    try:
        validate()
        env_result = update_local_env()
        update_docs()
        compile_paths = [
            "apps/api/app/core/config.py",
            "apps/api/app/main.py",
            "apps/api/app/providers/mt5_live.py",
            "apps/api/app/services/live_market_data.py",
            "tests/test_live_market_data.py",
            "scripts/apply-build-1.0.1.py",
        ]
        for relative in compile_paths:
            path = ROOT / relative
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
    except Exception as exc:
        print(f"Build 1.0.1 updater stopped: {exc}", file=sys.stderr)
        print("No Git commit or push was attempted.", file=sys.stderr)
        return 2

    print("Nexora Build 1.0.1 applied successfully.")
    print(env_result)
    print("Updated the master handoff, implementation status, architecture, API README and file/function inventory.")
    print("Added an additive SQLite migration for raw MT5 timestamp provenance; existing snapshots were not rewritten.")
    print("The .data database and existing historical/paper records were not packaged or deleted.")
    print("Next: restart the backend, reconnect MT5, and capture a new seven-pair snapshot.")
    print("Then run pytest and the dashboard production build before committing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
