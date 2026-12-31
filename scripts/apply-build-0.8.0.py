from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "Everything about project" / "Everythign about Project.txt"
INVENTORY = ROOT / "docs" / "FILE_AND_FUNCTION_INVENTORY.md"
MARKER = "BUILD 0.8.0 — POINT-IN-TIME INTELLIGENCE & HISTORICAL MULTI-AGENT REPLAY"


def patch_once(path: Path, old: str, new: str, description: str) -> None:
    content = path.read_text(encoding="utf-8")
    if new in content:
        return
    if old not in content:
        raise RuntimeError(f"Could not safely locate {description} in {path.relative_to(ROOT)}")
    path.write_text(content.replace(old, new, 1), encoding="utf-8", newline="\n")


def main() -> int:
    required = [
        "apps/api/app/core/database.py",
        "apps/api/app/main.py",
        "apps/api/app/api/point_in_time.py",
        "apps/api/README.md",
        "apps/api/app/domain/point_in_time_schemas.py",
        "apps/api/app/services/point_in_time.py",
        "apps/api/app/services/historical_replay.py",
        "apps/api/app/services/agent_runtime.py",
        "apps/api/app/services/orchestrator.py",
        "apps/dashboard/src/PointInTimeReplayPanel.tsx",
        "apps/dashboard/src/DataHub.tsx",
        "tests/test_point_in_time_replay.py",
        "README.md",
        "docs/ARCHITECTURE.md",
        "docs/IMPLEMENTATION_STATUS.md",
        "docs/BUILD_0.8.0_HANDOFF.txt",
        "docs/BUILD_0.8.0_INVENTORY_APPENDIX.md",
    ]
    missing = [name for name in required if not (ROOT / name).is_file()]
    if missing:
        print("Build 0.8.0 overlay is incomplete:", *missing, sep="\n - ", file=sys.stderr)
        return 2

    # Add the temporal replay controls to the existing Data Hub.
    data_hub = ROOT / "apps/dashboard/src/DataHub.tsx"
    source = data_hub.read_text(encoding="utf-8")
    if "import PointInTimeReplayPanel from './PointInTimeReplayPanel'" not in source:
        marker = "import TickResearchPanel from './TickResearchPanel'"
        if marker not in source:
            raise RuntimeError("Could not locate the TickResearchPanel import in DataHub.tsx")
        source = source.replace(marker, marker + "\nimport PointInTimeReplayPanel from './PointInTimeReplayPanel'", 1)
    if "<PointInTimeReplayPanel />" not in source:
        marker = "      <TickResearchPanel />"
        if marker not in source:
            raise RuntimeError("Could not locate the TickResearchPanel component in DataHub.tsx")
        source = source.replace(marker, marker + "\n      <PointInTimeReplayPanel />", 1)
    source = source.replace("FOREX DATA INTELLIGENCE / BUILD 0.7.0", "FOREX DATA INTELLIGENCE / BUILD 0.8.0")
    data_hub.write_text(source, encoding="utf-8", newline="\n")

    # Keep root health/checkpoint metadata and package metadata aligned.
    routes = ROOT / "apps/api/app/api/routes.py"
    route_text = routes.read_text(encoding="utf-8")
    route_text = route_text.replace('"release": "0.7.0"', '"release": "0.8.0"')
    route_text = route_text.replace("code_version='0.7.0'", "code_version='0.8.0'")
    routes.write_text(route_text, encoding="utf-8", newline="\n")

    pyproject = ROOT / "pyproject.toml"
    if pyproject.is_file():
        package_text = pyproject.read_text(encoding="utf-8")
        package_text = package_text.replace('version = "0.7.0"', 'version = "0.8.0"', 1)
        pyproject.write_text(package_text, encoding="utf-8", newline="\n")

    # Create only the new additive tables. Existing bars, events, tick archive,
    # paper state and credentials are not migrated, overwritten or deleted.
    sys.path.insert(0, str(ROOT))
    from apps.api.app.core.database import init_db
    init_db()

    if MASTER.is_file():
        content = MASTER.read_text(encoding="utf-8")
        if MARKER not in content:
            content = re.sub(r"(?m)^Version: 0\.7\.0$", "Version: 0.8.0", content, count=1)
            content = re.sub(
                r"(?m)^Status: Build 0\.7\.0 .*?$",
                "Status: Build 0.8.0 adds append-only point-in-time facts/bars, explicit availability policies, and chronological historical replay through the shared multi-agent orchestrator. Live feeds and real execution remain disabled.",
                content, count=1,
            )
            content += "\n\n" + (ROOT / "docs/BUILD_0.8.0_HANDOFF.txt").read_text(encoding="utf-8")
            MASTER.write_text(content, encoding="utf-8", newline="\n")

    if INVENTORY.is_file():
        content = INVENTORY.read_text(encoding="utf-8")
        appendix_marker = "## Build 0.8.0 additions"
        if appendix_marker not in content:
            content = re.sub(r"(?m)^# File and function inventory — build 0\.7\.0$",
                             "# File and function inventory — build 0.8.0", content, count=1)
            content = re.sub(r"(?m)^- Tracked project source files .*?$",
                             "- Tracked project source files (excluding runtime data/caches): **124** (122 project files + this inventory + the master TXT).",
                             content, count=1)
            content = re.sub(r"(?m)^- Python named function/method definitions:.*?$",
                             "- Python named function/method definitions: **203** (142 application, 48 tests/fixtures, 13 updater/tooling).",
                             content, count=1)
            content = re.sub(r"(?m)^- TypeScript/TSX named function/component definitions:.*?$",
                             "- TypeScript/TSX named function/component definitions: **32**.", content, count=1)
            content = re.sub(r"(?m)^- Total named function/method definitions:.*?$",
                             "- Total named function/method definitions: **235**.", content, count=1)
            content += "\n\n" + (ROOT / "docs/BUILD_0.8.0_INVENTORY_APPENDIX.md").read_text(encoding="utf-8")
            INVENTORY.write_text(content, encoding="utf-8", newline="\n")

    print("Nexora Build 0.8.0 additive temporal schema initialized.")
    print("Data Hub now includes point-in-time CSV import and historical multi-agent replay.")
    print("Existing .data, .env, tick archive, legacy bars/events and paper records were preserved.")
    print("No provider download, broker connection, API secret or real order route was activated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
