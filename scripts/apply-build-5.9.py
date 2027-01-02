from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "918c6214e85d51e65c69c48caca3511c90e345d1"
RELEASE = "Nexora Build 5.9.0 Paper Engine Recovery and Reconciliation"

API_PATH = Path("apps/api/app/api/paper_engine.py")
MAIN_PATH = Path("apps/api/app/main.py")
README_PATH = Path("README.md")
MANIFEST_PATH = Path("BUILD_MANIFEST.json")

SERVICE_PATH = Path("apps/api/app/services/paper_engine_reconciliation.py")
TEST_PATH = Path("tests/test_paper_engine_reconciliation.py")
DOC_PATH = Path("docs/BUILD_5.9_PAPER_ENGINE_RECOVERY.md")
HANDOFF_PATH = Path("README-BUILD-5.9.txt")
SCRIPT_PATH = Path("scripts/apply-build-5.9.py")

SERVICE_IMPORT = '''from ..services.paper_engine_reconciliation import (
    run_paper_engine_reconciliation,
    list_paper_engine_reconciliation_runs,
    get_paper_engine_reconciliation_run,
)
'''

ROUTES = '''

@router.post("/reconciliation/run")
def run_reconciliation():
    try:
        return run_paper_engine_reconciliation()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/reconciliation/runs")
def reconciliation_runs(limit: int = 50):
    try:
        return list_paper_engine_reconciliation_runs(limit=limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/reconciliation/runs/{run_id}")
def reconciliation_run(run_id: str):
    result = get_paper_engine_reconciliation_run(run_id)
    if result is None:
        raise HTTPException(404, "Reconciliation run not found.")
    return result
'''


def fail(message: str) -> None:
    raise SystemExit(f"Build 5.9 apply stopped: {message}")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        fail(f"expected one exact anchor for {label}; found {count}")
    return source.replace(old, new, 1)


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

    for path in (API_PATH, MAIN_PATH, README_PATH, MANIFEST_PATH,
                 SERVICE_PATH, TEST_PATH, DOC_PATH, HANDOFF_PATH, SCRIPT_PATH):
        if not (ROOT / path).is_file():
            fail(f"required overlay/project file is missing: {path.as_posix()}")

    dirty = run_git("status", "--porcelain", "--",
                    API_PATH.as_posix(), MAIN_PATH.as_posix(), README_PATH.as_posix(), MANIFEST_PATH.as_posix())
    if dirty:
        fail("one or more target files already have local changes; review/stash them before applying:\n" + dirty)

    api = (ROOT / API_PATH).read_text(encoding="utf-8")
    main_source = (ROOT / MAIN_PATH).read_text(encoding="utf-8")
    readme = (ROOT / README_PATH).read_text(encoding="utf-8")
    manifest = json.loads((ROOT / MANIFEST_PATH).read_text(encoding="utf-8"))

    api = replace_once(
        api,
        '''    protect_paper_position, close_paper_position, paper_engine_state,
)
router = APIRouter''',
        '''    protect_paper_position, close_paper_position, paper_engine_state,
)
''' + SERVICE_IMPORT + '''router = APIRouter''',
        "paper-engine reconciliation imports",
    )
    api = api.rstrip() + ROUTES + "\n"
    main_source = replace_once(main_source, 'version="5.8.0"', 'version="5.9.0"', "FastAPI version")
    main_source = replace_once(main_source, '"release": "5.8.0"', '"release": "5.9.0"', "root release")
    readme = replace_once(
        readme,
        "**Release:** Build 4.5.0 — Historical Data Quality Gate",
        "**Release:** Build 5.9.0 — Paper Engine Recovery and Reconciliation",
        "README release line",
    )
    marker = "## Nexora Build 5.8.0\n\nOrder-lifecycle reliability: serialized paper-order state transitions, strict fill idempotency, reserved exit quantities, safe cancel retries, and replayable close requests. Live broker execution remains disabled."
    readme = replace_once(
        readme,
        marker,
        marker + "\n\n## Nexora Build 5.9.0\n\nPaper-engine recovery diagnostics: a full-ledger consistency scan, separate pending-order/open-position status, and append-only reconciliation reports. The original trade ledger is never automatically repaired or rewritten.",
        "README Build 5.9 insertion point",
    )

    # Write the exact source additions extracted with this overlay.
    (ROOT / API_PATH).write_text(api, encoding="utf-8", newline="\n")
    (ROOT / MAIN_PATH).write_text(main_source, encoding="utf-8", newline="\n")
    (ROOT / README_PATH).write_text(readme, encoding="utf-8", newline="\n")

    manifest["release"] = RELEASE
    manifest["baseline_branch"] = "main"
    manifest["baseline_commit"] = BASELINE
    files = manifest.setdefault("files", {})
    for path in (API_PATH, MAIN_PATH, README_PATH, SERVICE_PATH, TEST_PATH,
                 DOC_PATH, HANDOFF_PATH, SCRIPT_PATH):
        if not (ROOT / path).is_file():
            fail(f"cannot hash missing file: {path.as_posix()}")
        files[path.as_posix()] = git_blob_hash(path)

    manifest["validation"] = {
        "overlay_python_syntax": "Passed before source writes",
        "reconciliation_focused_tests": "Must pass locally before approval",
        "order_lifecycle_regression_tests": "Must pass locally before approval",
        "full_project_suite": "Must pass scripts/run-tests.ps1 before approval",
        "dashboard_production_build": "Must pass locally before approval",
        "runtime_restart_review": "Operator must review persisted pending orders and open positions after restart",
    }
    manifest["safety"] = {
        "provider_network_requests_during_apply": 0,
        "historical_downloads": 0,
        "archive_writes_during_apply": 0,
        "paper_orders_created_during_apply": 0,
        "original_orders_fills_positions_events_modified_by_reconciliation": 0,
        "broker_orders_sent": 0,
        "live_trading_enabled": False,
    }
    (ROOT / MANIFEST_PATH).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")

    # Verify every manifest entry against Git's own path-aware blob hashing.
    mismatches = []
    for rel, expected in files.items():
        path = Path(rel)
        if not (ROOT / path).is_file():
            mismatches.append(f"missing:{rel}")
            continue
        actual = git_blob_hash(path)
        if actual != expected:
            mismatches.append(f"hash:{rel}:{expected}:{actual}")
    if mismatches:
        fail("manifest hash verification failed:\n" + "\n".join(mismatches))

    print("Applied Nexora Build 5.9.0 Paper Engine Recovery and Reconciliation.")
    print("Added full paper-ledger consistency checks and append-only reconciliation audit reports.")
    print("Updated paper-engine API routes, API version and BUILD_MANIFEST.json.")
    print(f"Verified {len(files)} manifest file hashes using Git blob hashing.")
    print("No market data was downloaded; no archives or original trade ledgers were modified.")
    print("Next: run focused tests and scripts\\run-tests.ps1; do not commit/push before owner approval.")


if __name__ == "__main__":
    main()
