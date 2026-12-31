from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "Everything about project" / "Everythign about Project.txt"
INVENTORY = ROOT / "docs" / "FILE_AND_FUNCTION_INVENTORY.md"
MARKER = "Build 0.9.0 — historical news and macro intelligence"


def patch_once(path: Path, old: str, new: str, description: str) -> None:
    content = path.read_text(encoding="utf-8")
    if new in content:
        return
    if old not in content:
        raise RuntimeError(f"Could not safely locate {description} in {path.relative_to(ROOT)}")
    path.write_text(content.replace(old, new, 1), encoding="utf-8", newline="\n")


def append_once(path: Path, marker: str, addition: str) -> None:
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    if marker not in content:
        content = content.rstrip() + "\n\n" + addition.strip() + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")


def main() -> int:
    required = [
        "apps/api/app/api/news_macro.py",
        "apps/api/app/domain/news_macro_schemas.py",
        "apps/api/app/services/news_macro_connectors.py",
        "apps/api/app/services/news_macro_intelligence.py",
        "apps/dashboard/src/NewsMacroPanel.tsx",
        "tests/test_news_macro_intelligence.py",
        "docs/BUILD_0.9.0_HANDOFF.txt",
        "docs/BUILD_0.9.0_FIX_1_HANDOFF.txt",
        "docs/BUILD_0.9.0_FIX_1_INVENTORY.md",
        "docs/BUILD_0.9.0_INVENTORY_APPENDIX.md",
        "docs/PROVIDER_SETUP_BUILD_0.9.0.md",
        "scripts/import-gdelt-gkg.py",
    ]
    missing = [name for name in required if not (ROOT / name).is_file()]
    if missing:
        print("Build 0.9.0 overlay is incomplete:", *missing, sep="\n - ", file=sys.stderr)
        return 2

    # Additive SQLite sync-audit storage. Existing PIT facts and legacy tables are unchanged.
    database = ROOT / "apps/api/app/core/database.py"
    schema = '''\n\nINTELLIGENCE_SCHEMA = """\nCREATE TABLE IF NOT EXISTS intelligence_sync_runs (\n sync_id TEXT PRIMARY KEY, provider_id TEXT NOT NULL, dataset_type TEXT NOT NULL,\n started_at TEXT NOT NULL, finished_at TEXT NOT NULL, status TEXT NOT NULL,\n request_json TEXT NOT NULL, records_seen INTEGER NOT NULL DEFAULT 0,\n facts_inserted INTEGER NOT NULL DEFAULT 0, duplicates_ignored INTEGER NOT NULL DEFAULT 0,\n error TEXT NOT NULL DEFAULT ''\n);\nCREATE INDEX IF NOT EXISTS idx_intelligence_sync_runs_time\n ON intelligence_sync_runs(finished_at DESC);\nCREATE TRIGGER IF NOT EXISTS intelligence_sync_runs_no_update BEFORE UPDATE ON intelligence_sync_runs\n BEGIN SELECT RAISE(ABORT, 'intelligence_sync_runs are append-only'); END;\nCREATE TRIGGER IF NOT EXISTS intelligence_sync_runs_no_delete BEFORE DELETE ON intelligence_sync_runs\n BEGIN SELECT RAISE(ABORT, 'intelligence_sync_runs are append-only'); END;\n"""\n'''
    source = database.read_text(encoding="utf-8")
    if "INTELLIGENCE_SCHEMA =" not in source:
        source = source.rstrip() + schema
    if "conn.executescript(INTELLIGENCE_SCHEMA)" not in source:
        old = "        conn.executescript(PIT_SCHEMA)"
        if old not in source:
            raise RuntimeError("Could not locate PIT schema initialization in database.py")
        source = source.replace(old, old + "\n        conn.executescript(INTELLIGENCE_SCHEMA)", 1)
    database.write_text(source, encoding="utf-8", newline="\n")

    # Register API router and update service metadata.
    main_file = ROOT / "apps/api/app/main.py"
    patch_once(main_file,
               "from .api.point_in_time import router as point_in_time_router\n",
               "from .api.point_in_time import router as point_in_time_router\nfrom .api.news_macro import router as news_macro_router\n",
               "news/macro API import")
    source = main_file.read_text(encoding="utf-8")
    if "app.include_router(news_macro_router)" not in source:
        patch_once(main_file, "app.include_router(point_in_time_router)\n",
                   "app.include_router(point_in_time_router)\napp.include_router(news_macro_router)\n",
                   "news/macro API registration")
    source = main_file.read_text(encoding="utf-8").replace('version="0.8.0"', 'version="0.9.0"')
    source = source.replace("point-in-time facts and bars, chronological multi-agent replay and paper-only research.",
                            "point-in-time facts/bars, historical news and macro intelligence, chronological multi-agent replay and paper-only research.")
    source = source.replace('"release": "0.8.0"', '"release": "0.9.0"')
    main_file.write_text(source, encoding="utf-8", newline="\n")

    # The overlay supplies the fully integrated orchestrator file directly.
    # Validate it rather than doing ambiguous substring replacement: both the
    # global root input and per-symbol context contain similar dictionary lines.
    orchestrator = ROOT / "apps/api/app/services/orchestrator.py"
    orchestrator_source = orchestrator.read_text(encoding="utf-8")
    required_orchestrator_markers = (
        "BUILD_0_9_0_NEWS_MACRO_CONTEXT_FIXED",
        "from .news_macro_intelligence import summarize_news_macro_facts",
        "from .point_in_time import list_facts_as_of",
        '"news_macro_context": news_macro_summary["by_symbol"].get(symbol, {})',
        '"news_macro_intelligence": news_macro_summary',
    )
    missing_orchestrator_markers = [marker for marker in required_orchestrator_markers
                                    if marker not in orchestrator_source]
    if missing_orchestrator_markers:
        raise RuntimeError(
            "Replace apps/api/app/services/orchestrator.py from the complete Build 0.9.0 overlay; "
            "the expected point-in-time-safe news/macro integration is missing: "
            + ", ".join(missing_orchestrator_markers)
        )

    # Mount the new panel inside the existing Data Hub.
    data_hub = ROOT / "apps/dashboard/src/DataHub.tsx"
    patch_once(data_hub,
               "import PointInTimeReplayPanel from './PointInTimeReplayPanel'\n",
               "import PointInTimeReplayPanel from './PointInTimeReplayPanel'\nimport NewsMacroPanel from './NewsMacroPanel'\n",
               "NewsMacroPanel import")
    patch_once(data_hub,
               "      <PointInTimeReplayPanel />\n",
               "      <PointInTimeReplayPanel />\n      <NewsMacroPanel />\n",
               "NewsMacroPanel mount")
    source = data_hub.read_text(encoding="utf-8").replace("FOREX DATA INTELLIGENCE / BUILD 0.8.0", "FOREX DATA INTELLIGENCE / BUILD 0.9.0")
    data_hub.write_text(source, encoding="utf-8", newline="\n")

    # Align health/checkpoint and Python package metadata without touching secrets.
    routes = ROOT / "apps/api/app/api/routes.py"
    source = routes.read_text(encoding="utf-8")
    source = source.replace('"release": "0.8.0"', '"release": "0.9.0"')
    source = source.replace("code_version='0.8.0'", "code_version='0.9.0'")
    routes.write_text(source, encoding="utf-8", newline="\n")
    pyproject = ROOT / "pyproject.toml"
    if pyproject.exists():
        source = pyproject.read_text(encoding="utf-8").replace('version = "0.8.0"', 'version = "0.9.0"', 1)
        pyproject.write_text(source, encoding="utf-8", newline="\n")

    # Add a blank provider-key placeholder to the template only. Never edit .env.
    env_example = ROOT / ".env.example"
    if env_example.exists():
        source = env_example.read_text(encoding="utf-8")
        if "NEXORA_FRED_API_KEY" not in source:
            source = source.rstrip() + "\n\n# Optional FRED/ALFRED API key; keep the real key in local .env only.\nNEXORA_FRED_API_KEY=\n"
            env_example.write_text(source, encoding="utf-8", newline="\n")

    # Release documentation. The master TXT remains the single authoritative handoff.
    readme = ROOT / "README.md"
    if readme.exists():
        source = readme.read_text(encoding="utf-8").replace("**Release:** Build 0.8.0", "**Release:** Build 0.9.0")
        readme.write_text(source, encoding="utf-8", newline="\n")
        append_once(readme, "## Build 0.9.0 — historical news and macro intelligence",
                    (ROOT / "docs/BUILD_0.9.0_HANDOFF.txt").read_text(encoding="utf-8"))
    api_readme = ROOT / "apps/api/README.md"
    if api_readme.exists():
        append_once(api_readme, "Build 0.9.0 exposes", "Build 0.9.0 exposes GDELT recent-news sync, FRED/ALFRED vintage-aware macro imports, timestamped economic-calendar CSV ingestion and a context-only news/macro replay agent. Provider requests occur only after explicit API/UI actions.")
    architecture = ROOT / "docs/ARCHITECTURE.md"
    if architecture.exists():
        append_once(architecture, "## Build 0.9.0 — news and macro intelligence",
                    (ROOT / "docs/BUILD_0.9.0_HANDOFF.txt").read_text(encoding="utf-8"))
    status = ROOT / "docs/IMPLEMENTATION_STATUS.md"
    if status.exists():
        source = status.read_text(encoding="utf-8").replace("implementation status — Build 0.8.0", "implementation status — Build 0.9.0")
        status.write_text(source, encoding="utf-8", newline="\n")
        append_once(status, "## Build 0.9.0 news/macro capability", "## Build 0.9.0 news/macro capability\n\n" + (ROOT / "docs/BUILD_0.9.0_HANDOFF.txt").read_text(encoding="utf-8"))

    if MASTER.exists():
        source = MASTER.read_text(encoding="utf-8")
        if MARKER not in source:
            source = re.sub(r"(?m)^Version: 0\.8\.0$", "Version: 0.9.0", source, count=1)
            source = re.sub(r"(?m)^Status: Build 0\.8\.0 .*?$",
                            "Status: Build 0.9.0 adds historical news/macro provider adapters, revision-aware macro ingestion, currency relevance triage and point-in-time replay context. Live feeds and real execution remain disabled.",
                            source, count=1)
            source += "\n\n" + (ROOT / "docs/BUILD_0.9.0_HANDOFF.txt").read_text(encoding="utf-8")
            MASTER.write_text(source, encoding="utf-8", newline="\n")

    # Record the post-install regression repair without changing the release version.
    if MASTER.exists():
        source = MASTER.read_text(encoding="utf-8")
        fix_handoff = (ROOT / "docs/BUILD_0.9.0_FIX_1_HANDOFF.txt").read_text(encoding="utf-8")
        if "BUILD 0.9.0 FIX 1 — SHARED ORCHESTRATOR REGRESSION REPAIR" not in source:
            MASTER.write_text(source.rstrip() + "\n\n" + fix_handoff.strip() + "\n",
                              encoding="utf-8", newline="\n")

    if INVENTORY.exists():
        source = INVENTORY.read_text(encoding="utf-8")
        if "## Build 0.9.0 additions" not in source:
            source = source.replace("# File and function inventory — build 0.8.0", "# File and function inventory — build 0.9.0", 1)
            source += "\n\n" + (ROOT / "docs/BUILD_0.9.0_INVENTORY_APPENDIX.md").read_text(encoding="utf-8")
            INVENTORY.write_text(source, encoding="utf-8", newline="\n")

    if INVENTORY.exists():
        source = INVENTORY.read_text(encoding="utf-8")
        fix_inventory = (ROOT / "docs/BUILD_0.9.0_FIX_1_INVENTORY.md").read_text(encoding="utf-8")
        if "## Build 0.9.0 Fix 1 additions" not in source:
            INVENTORY.write_text(source.rstrip() + "\n\n" + fix_inventory.strip() + "\n",
                                 encoding="utf-8", newline="\n")

    status = ROOT / "docs/IMPLEMENTATION_STATUS.md"
    if status.exists():
        source = status.read_text(encoding="utf-8")
        if "Build 0.9.0 Fix 1" not in source:
            source = source.rstrip() + "\n\n## Build 0.9.0 Fix 1\n\nThe shared orchestrator regression is repaired. Normal scans use current observed facts; historical replay uses only facts in its immutable snapshot. Regression tests cover both behaviours.\n"
            status.write_text(source, encoding="utf-8", newline="\n")

    # Compile new Python files before initializing only the additive sync-audit table.
    import compileall
    compile_targets = [ROOT / x for x in required if x.endswith(".py")]
    for path in compile_targets:
        if not compileall.compile_file(str(path), quiet=1):
            print(f"Python compilation failed: {path.relative_to(ROOT)}", file=sys.stderr)
            return 3
    sys.path.insert(0, str(ROOT))
    from apps.api.app.core.database import init_db
    init_db()

    print("Nexora Build 0.9.0 news/macro intelligence initialized.")
    print("Added GDELT DOC recent search, bounded GDELT GKG historical import, FRED/ALFRED vintages, timestamped release CSV import and replay agent context.")
    print("Existing .data, .env, PIT facts/bars, tick archives, legacy records and paper state were preserved.")
    print("No provider request, broker connection, secret creation or real order route was activated by this updater.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
