from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "Everything about project" / "Everythign about Project.txt"
INVENTORY = ROOT / "docs" / "FILE_AND_FUNCTION_INVENTORY.md"
MARKER = "BUILD 0.6.0 — HISTORICAL TICK DATA FOUNDATION"


def main() -> int:
    required = [
        ROOT / "apps/api/app/providers/historical.py",
        ROOT / "apps/api/app/providers/dukascopy_s3.py",
        ROOT / "apps/api/app/services/tick_archive.py",
        ROOT / "apps/api/app/services/tick_ingestion.py",
        ROOT / "scripts/download-forex-ticks.py",
        ROOT / "tests/test_historical_ticks.py",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        print("Build 0.6.0 overlay is incomplete:", *missing, sep="\n - ", file=sys.stderr)
        return 2

    # Import the new DB initializer only after the overlay has replaced the code.
    sys.path.insert(0, str(ROOT))
    from apps.api.app.core.database import init_db

    init_db()  # CREATE TABLE IF NOT EXISTS; existing .data records are preserved.

    if MASTER.is_file():
        content = MASTER.read_text(encoding="utf-8")
        if MARKER not in content:
            content = re.sub(r"(?m)^Version: 0\.5\.0$", "Version: 0.6.0", content, count=1)
            content = re.sub(
                r"(?m)^Status: Build 0\.5\.0 .*?$",
                "Status: Build 0.6.0 adds a disabled-by-default historical tick archive foundation with resumable Dukascopy S3 ingestion, Parquet storage and per-day provenance. Live broker feeds and real execution remain disabled.",
                content,
                count=1,
            )
            content += "\n\n" + (ROOT / "docs/BUILD_0.6.0_HANDOFF.txt").read_text(encoding="utf-8")
            MASTER.write_text(content, encoding="utf-8", newline="\n")
    else:
        print("Warning: master handoff not found; standalone handoff file is included in the release.")

    if INVENTORY.is_file():
        content = INVENTORY.read_text(encoding="utf-8")
        inventory_marker = "## Build 0.6.0 additions"
        if inventory_marker not in content:
            content = re.sub(r"(?m)^# File and function inventory — build 0\.5\.0$", "# File and function inventory — build 0.6.0", content, count=1)
            content += "\n\n" + (ROOT / "docs/BUILD_0.6.0_INVENTORY_APPENDIX.md").read_text(encoding="utf-8")
            INVENTORY.write_text(content, encoding="utf-8", newline="\n")

    print("Nexora Build 0.6.0 schema initialized.")
    print("Existing .data and .env were not deleted, replaced or migrated destructively.")
    print("Historical downloads remain disabled until the local data-rights and S3 settings are explicitly enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
