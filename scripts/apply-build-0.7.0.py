from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "Everything about project" / "Everythign about Project.txt"
INVENTORY = ROOT / "docs" / "FILE_AND_FUNCTION_INVENTORY.md"
MARKER = "BUILD 0.7.0 — TICK-DERIVED RESEARCH ENGINE"

BAR_SCHEMA = '''
CREATE TABLE IF NOT EXISTS historical_tick_bar_days (
 provider_id TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
 session_date TEXT NOT NULL, status TEXT NOT NULL,
 source_parquet_sha256 TEXT, parquet_path TEXT, parquet_sha256 TEXT,
 tick_count INTEGER NOT NULL DEFAULT 0, bar_count INTEGER NOT NULL DEFAULT 0,
 first_bucket_ts_ms INTEGER, last_bucket_ts_ms INTEGER,
 aggregation_version TEXT NOT NULL, error TEXT, attempted_at TEXT,
 completed_at TEXT, updated_at TEXT NOT NULL,
 PRIMARY KEY(provider_id,symbol,timeframe,session_date)
);
CREATE INDEX IF NOT EXISTS idx_tick_bar_days_symbol_tf_date
 ON historical_tick_bar_days(provider_id,symbol,timeframe,session_date);
CREATE INDEX IF NOT EXISTS idx_tick_bar_days_status
 ON historical_tick_bar_days(provider_id,status,updated_at);
'''


def patch_once(path: Path, old: str, new: str, description: str) -> None:
    content = path.read_text(encoding="utf-8")
    if new in content:
        return
    if old not in content:
        raise RuntimeError(f"Could not safely locate the expected {description} patch point in {path.relative_to(ROOT)}")
    path.write_text(content.replace(old, new, 1), encoding="utf-8", newline="\n")


def main() -> int:
    required = [
        ROOT / "apps/api/app/api/tick_research.py",
        ROOT / "apps/api/app/services/tick_bars.py",
        ROOT / "apps/api/app/services/tick_research.py",
        ROOT / "apps/api/app/services/tick_maintenance.py",
        ROOT / "apps/dashboard/src/TickResearchPanel.tsx",
        ROOT / "scripts/build-forex-tick-bars.py",
        ROOT / "scripts/rebuild-forex-tick-archive.py",
        ROOT / "tests/test_tick_research.py",
        ROOT / "README.md",
        ROOT / "apps/api/README.md",
        ROOT / "docs/IMPLEMENTATION_STATUS.md",
        ROOT / "docs/ARCHITECTURE.md",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        print("Build 0.7.0 overlay is incomplete:", *missing, sep="\n - ", file=sys.stderr)
        return 2

    database_file = ROOT / "apps/api/app/core/database.py"
    database_text = database_file.read_text(encoding="utf-8")
    if "CREATE TABLE IF NOT EXISTS historical_tick_bar_days" not in database_text:
        closing = database_text.rfind('"""')
        if closing < 0:
            raise RuntimeError("Could not find the SQLite schema boundary in database.py")
        database_file.write_text(
            database_text[:closing] + BAR_SCHEMA + database_text[closing:],
            encoding="utf-8", newline="\n",
        )

    # Keep package metadata aligned with the source/API release.
    pyproject_file = ROOT / "pyproject.toml"
    pyproject_text = pyproject_file.read_text(encoding="utf-8")
    pyproject_text = pyproject_text.replace('version = "0.6.0"', 'version = "0.7.0"', 1)
    pyproject_file.write_text(pyproject_text, encoding="utf-8", newline="\n")

    # Update the older API's release metadata without rewriting unrelated routes.
    routes_file = ROOT / "apps/api/app/api/routes.py"
    routes_text = routes_file.read_text(encoding="utf-8")
    routes_text = routes_text.replace('"release": "0.6.0"', '"release": "0.7.0"')
    routes_text = routes_text.replace("code_version='0.6.0'", "code_version='0.7.0'")
    routes_file.write_text(routes_text, encoding="utf-8", newline="\n")

    # Add the research panel to the existing Data Hub without disturbing its state logic.
    data_hub = ROOT / "apps/dashboard/src/DataHub.tsx"
    hub_text = data_hub.read_text(encoding="utf-8")
    import_line = "import { useEffect, useState } from 'react'"
    import_new = import_line + "\nimport TickResearchPanel from './TickResearchPanel'"
    if "import TickResearchPanel from './TickResearchPanel'" not in hub_text:
        if import_line not in hub_text:
            raise RuntimeError("Could not locate DataHub React imports")
        hub_text = hub_text.replace(import_line, import_new, 1)
    marker = "      <section className=\"panel\">"
    if "<TickResearchPanel />" not in hub_text:
        if marker not in hub_text:
            raise RuntimeError("Could not locate DataHub panel insertion point")
        hub_text = hub_text.replace(marker, "      <TickResearchPanel />\n" + marker, 1)
    hub_text = hub_text.replace("FOREX DATA INTELLIGENCE / BUILD 0.6.0", "FOREX DATA INTELLIGENCE / BUILD 0.7.0")
    data_hub.write_text(hub_text, encoding="utf-8", newline="\n")

    sys.path.insert(0, str(ROOT))
    from apps.api.app.core.database import init_db
    init_db()

    if MASTER.is_file():
        content = MASTER.read_text(encoding="utf-8")
        if MARKER not in content:
            content = re.sub(r"(?m)^Version: 0\.6\.0$", "Version: 0.7.0", content, count=1)
            content = re.sub(
                r"(?m)^Status: Build 0\.6\.0 .*?$",
                "Status: Build 0.7.0 adds UTC tick-derived bid/ask/mid/spread bars, quote-side historical research backtesting, archive-normalizer repair and automated GitHub CI. Live broker feeds and real execution remain disabled.",
                content, count=1,
            )
            handoff = ROOT / "docs/BUILD_0.7.0_HANDOFF.txt"
            content += "\n\n" + handoff.read_text(encoding="utf-8")
            MASTER.write_text(content, encoding="utf-8", newline="\n")

    if INVENTORY.is_file():
        content = INVENTORY.read_text(encoding="utf-8")
        appendix_marker = "## Build 0.7.0 additions"
        if appendix_marker not in content:
            content = re.sub(r"(?m)^# File and function inventory — build 0\.6\.0$", "# File and function inventory — build 0.7.0", content, count=1)
            content = content.replace("contains eight symbols", "contains seven symbols")
            content = content.replace("eight Forex research pairs", "seven Forex research pairs")
            content = content.replace("eight bundled synthetic demo CSVs", "seven bundled synthetic demo CSVs")
            content = re.sub(
                r"(?m)^- Final distributable ZIP file count.*$",
                "- Tracked project source files (excluding runtime data/caches): **115** (113 project files + this inventory + the master TXT).",
                content, count=1,
            )
            content = re.sub(
                r"(?m)^- Python named function/method definitions:.*$",
                "- Python named function/method definitions: **167** (117 application, 39 tests/fixtures, 11 updater/tooling).",
                content, count=1,
            )
            content = re.sub(
                r"(?m)^- TypeScript/TSX named function/component definitions:.*$",
                "- TypeScript/TSX named function/component definitions: **26**.",
                content, count=1,
            )
            content = re.sub(
                r"(?m)^- Total named function/method definitions:.*$",
                "- Total named function/method definitions: **193**.",
                content, count=1,
            )
            content += "\n\n" + (ROOT / "docs/BUILD_0.7.0_INVENTORY_APPENDIX.md").read_text(encoding="utf-8")
            INVENTORY.write_text(content, encoding="utf-8", newline="\n")

    print("Nexora Build 0.7.0 schema initialized and source metadata updated.")
    print("Existing .data, .env and archived tick files were not deleted or replaced.")
    print("No network provider, broker account or real execution was activated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
