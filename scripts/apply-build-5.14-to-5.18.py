from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "a8d49c4f2c5e5d262b8bed9c5a3232c98f2d7e13"
RELEASE = "Nexora Builds 5.14–5.18 — Historical Archive Readiness Software"

API_PATH = Path("apps/api/app/api/data_operations.py")
MAIN_PATH = Path("apps/api/app/main.py")
README_PATH = Path("README.md")
MANIFEST_PATH = Path("BUILD_MANIFEST.json")
SERVICE_PATH = Path("apps/api/app/services/archive_readiness.py")
CLI_PATH = Path("scripts/audit-forex-archive-range.py")
AUDIT_PATH = Path("scripts/audit-build-5.14-to-5.18.py")
TEST_PATH = Path("tests/test_archive_readiness.py")
DOC_PATH = Path("docs/BUILDS_5.14_TO_5.18_ARCHIVE_READINESS.md")
ROADMAP_PATH = Path("docs/SOFTWARE_COMPLETION_BEFORE_FINAL_DATA.md")
HANDOFF_PATH = Path("README-BUILDS-5.14-5.18.txt")
SCRIPT_PATH = Path("scripts/apply-build-5.14-to-5.18.py")

API_IMPORT_ANCHOR = "from ..services.data_quality import audit_historical_tick_archive"
API_IMPORT = API_IMPORT_ANCHOR + "\nfrom ..services.archive_readiness import build_archive_readiness_plan"
API_ROUTE = '''

@router.get("/readiness-plan")
def historical_archive_readiness_plan(
    start_date: date,
    end_date: date,
    symbols: str = Query(default="EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,USDCHF,NZDUSD"),
    timeframes: str = Query(default="1m,5m,15m,30m,1h,4h,1d"),
    provider_id: str = "dukascopy_s3",
):
    """Return a zero-network full-range acquisition and storage plan."""
    try:
        selected_symbols = [item.strip() for item in symbols.split(",") if item.strip()]
        selected_timeframes = [item.strip() for item in timeframes.split(",") if item.strip()]
        return build_archive_readiness_plan(
            symbols=selected_symbols, timeframes=selected_timeframes,
            start_date=start_date, end_date=end_date, provider_id=provider_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
'''


def fail(message: str) -> None:
    raise SystemExit(f"Build 5.14–5.18 apply stopped: {message}")


def run_git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True, encoding="utf-8",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        fail(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def git_blob_hash(path: Path) -> str:
    return run_git("hash-object", "--", path.as_posix())


def main() -> None:
    if not ROOT.is_dir():
        fail("project root was not found")
    branch = run_git("branch", "--show-current")
    if branch != "main":
        fail(f"expected branch main, found {branch!r}; switch to main and pull first")
    head = run_git("rev-parse", "HEAD")
    if head != BASELINE:
        fail(f"expected baseline {BASELINE}, found {head}; update local main before applying")

    release_files = (
        SERVICE_PATH, CLI_PATH, AUDIT_PATH, TEST_PATH, DOC_PATH,
        ROADMAP_PATH, HANDOFF_PATH, SCRIPT_PATH,
    )
    for path in release_files:
        if not (ROOT / path).is_file():
            fail(f"required overlay file is missing: {path.as_posix()}")
    for path in (API_PATH, MAIN_PATH, README_PATH, MANIFEST_PATH):
        if not (ROOT / path).is_file():
            fail(f"required project file is missing: {path.as_posix()}")

    target_files = (API_PATH, MAIN_PATH, README_PATH, MANIFEST_PATH)
    dirty = run_git("status", "--porcelain", "--", *(p.as_posix() for p in target_files))
    if dirty:
        fail("one or more target files already have local changes; review/stash them before applying:\n" + dirty)

    # Validate all packaged Python files before changing project source.
    for source_path in (SERVICE_PATH, CLI_PATH, AUDIT_PATH, TEST_PATH, SCRIPT_PATH):
        try:
            ast.parse((ROOT / source_path).read_text(encoding="utf-8"), filename=source_path.as_posix())
        except SyntaxError as exc:
            fail(f"packaged Python syntax failed in {source_path}: {exc}")

    api = (ROOT / API_PATH).read_text(encoding="utf-8")
    main_source = (ROOT / MAIN_PATH).read_text(encoding="utf-8")
    readme = (ROOT / README_PATH).read_text(encoding="utf-8")
    manifest = json.loads((ROOT / MANIFEST_PATH).read_text(encoding="utf-8"))

    if api.count(API_IMPORT_ANCHOR) != 1:
        fail("expected exactly one data-quality service import anchor")
    api = api.replace(API_IMPORT_ANCHOR, API_IMPORT, 1)
    if "@router.get(\"/quality\")" not in api:
        fail("existing bounded archive quality endpoint was not found")
    if "@router.get(\"/readiness-plan\")" in api:
        fail("archive readiness route already exists; refusing duplicate registration")
    api = api.rstrip() + API_ROUTE + "\n"

    if main_source.count('version="5.13.0"') != 1:
        fail("expected exactly one FastAPI 5.13.0 version marker")
    if main_source.count('"release": "5.13.0"') != 1:
        fail("expected exactly one root 5.13.0 release marker")
    main_source = main_source.replace('version="5.13.0"', 'version="5.18.0"', 1)
    main_source = main_source.replace('"release": "5.13.0"', '"release": "5.18.0"', 1)

    old_release = "**Release:** Builds 5.11–5.13 — Combined System Verification"
    new_release = "**Release:** Builds 5.14–5.18 — Historical Archive Readiness Software"
    if readme.count(old_release) != 1:
        fail("expected the current 5.11–5.13 README release marker exactly once")
    readme = readme.replace(old_release, new_release, 1)
    readme_anchor = "## Nexora Builds 5.11–5.13 — Combined System Verification"
    readme_section = '''## Nexora Builds 5.14–5.18 — Historical Archive Readiness Software

This release adds a strict read-only planner for full-range acquisition sizing, a sample-based storage estimate that includes selected timeframe Parquet, and a sequential long-range integrity audit built from the existing 31-day quality checker. It does not download market data. The final full-history acquisition and laptop run remain a later, explicitly approved operational step after the remaining product software is completed.

- **5.14:** Long-range, bounded acquisition and coverage plan.
- **5.15:** Measured storage estimates from existing raw, normalized tick and per-timeframe bar files; unknown samples remain unknown.
- **5.16:** Sequential read-only quality audit across long date ranges.
- **5.17:** Seven-pair/timeframe coverage matrix with visible missing/no-data/failed sessions.
- **5.18:** Research-readiness result and an operator CLI/API plan. Planning and auditing never download provider data.

The full product software is not declared complete by this data-readiness release. See `docs/SOFTWARE_COMPLETION_BEFORE_FINAL_DATA.md` for the remaining software sequence before the final bulk-data download and end-to-end laptop run.

'''
    if readme.count(readme_anchor) != 1:
        fail("expected the previous combined-release section exactly once")
    readme = readme.replace(readme_anchor, readme_section.rstrip() + "\n\n" + readme_anchor, 1)

    # All exact anchors and package files are validated before the first project write.
    (ROOT / API_PATH).write_text(api, encoding="utf-8", newline="\n")
    (ROOT / MAIN_PATH).write_text(main_source, encoding="utf-8", newline="\n")
    (ROOT / README_PATH).write_text(readme, encoding="utf-8", newline="\n")

    manifest["release"] = RELEASE
    manifest["baseline_branch"] = "main"
    manifest["baseline_commit"] = BASELINE
    files = manifest.setdefault("files", {})
    for path in (
        API_PATH, MAIN_PATH, README_PATH, SERVICE_PATH, CLI_PATH, AUDIT_PATH,
        TEST_PATH, DOC_PATH, ROADMAP_PATH, HANDOFF_PATH, SCRIPT_PATH,
    ):
        if not (ROOT / path).is_file():
            fail(f"cannot hash missing release file: {path.as_posix()}")
        files[path.as_posix()] = git_blob_hash(path)

    manifest["validation"] = {
        "overlay_python_syntax": "Passed before project source writes",
        "build_5_14_planning_and_storage_tests": "Must pass locally before approval",
        "build_5_16_long_range_read_only_audit_tests": "Must pass locally before approval",
        "build_5_17_coverage_matrix_tests": "Must pass locally before approval",
        "build_5_18_api_and_release_safety_tests": "Must pass locally before approval",
        "source_manifest_audit": "Must pass locally before approval",
        "full_backend_pytest_suite": "Must pass scripts/run-tests.ps1 before approval",
        "dashboard_production_build": "Must pass scripts/run-tests.ps1 before approval",
    }
    manifest["safety"] = {
        "provider_network_requests_during_apply": 0,
        "provider_network_requests_during_tests": 0,
        "historical_downloads": 0,
        "archive_writes_during_apply": 0,
        "archive_writes_during_read_only_audit": 0,
        "database_writes_during_planning_or_audit": 0,
        "paper_orders_created": 0,
        "broker_orders_sent": 0,
        "live_trading_enabled": False,
    }
    manifest["excluded"] = [
        ".data/", ".env", ".venv/", "node_modules/", "SQLite databases",
        "AWS/FRED/broker credentials", "downloaded market data", "Parquet archives",
        "MT5 terminal files", "generated readiness reports",
    ]
    (ROOT / MANIFEST_PATH).write_text(json.dumps(manifest, indent=2) + "\n",
                                      encoding="utf-8", newline="\n")

    mismatches = []
    for relative, expected in files.items():
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            mismatches.append(f"unsafe:{relative}")
            continue
        if not (ROOT / path).is_file():
            mismatches.append(f"missing:{relative}")
            continue
        actual = git_blob_hash(path)
        if actual != expected:
            mismatches.append(f"hash:{relative}:{expected}:{actual}")
    if mismatches:
        fail("manifest hash verification failed:\n" + "\n".join(mismatches))

    print("Applied Nexora Builds 5.14–5.18 Historical Archive Readiness Software.")
    print("Added read-only long-range planner, measured storage samples and sequential archive audit.")
    print("Added seven-pair/timeframe coverage matrix and local readiness CLI/API plan.")
    print(f"Verified {len(files)} manifest file hashes using Git blob hashing.")
    print("No provider request, historical download, archive write, database write or order was made.")
    print("Next: run focused tests, archive audit tests, full pytest and dashboard build; do not commit/push before owner review.")


if __name__ == "__main__":
    main()
