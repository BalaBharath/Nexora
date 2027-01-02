from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "453f533c42e5c475cebc12c6e32bd8677a17fee5"
RELEASE = "Nexora Builds 5.11–5.13 Combined System Verification"

MAIN_PATH = Path("apps/api/app/main.py")
README_PATH = Path("README.md")
MANIFEST_PATH = Path("BUILD_MANIFEST.json")
TEST_PATH = Path("tests/test_build_5_11_to_5_13.py")
DOC_PATH = Path("docs/BUILDS_5.11_TO_5.13_COMBINED_VERIFICATION.md")
HANDOFF_PATH = Path("README-BUILDS-5.11-5.13.txt")
AUDIT_PATH = Path("scripts/audit-build-5.11-to-5.13.py")
SCRIPT_PATH = Path("scripts/apply-build-5.11-to-5.13.py")

TARGETS = (MAIN_PATH, README_PATH, MANIFEST_PATH)
RELEASE_FILES = (
    MAIN_PATH, README_PATH, TEST_PATH, DOC_PATH, HANDOFF_PATH, AUDIT_PATH, SCRIPT_PATH,
)

README_RELEASE_OLD = "**Release:** Build 5.10.0 — Mode-Aware Paper Risk Governance"
README_RELEASE_NEW = "**Release:** Builds 5.11–5.13 — Combined System Verification"
README_EXECUTION_LINE = "**Execution:** Research, paper and optional read-only broker quote snapshots; real order execution remains hard-disabled."
README_INSERT = """**Execution:** Research, paper and optional read-only broker quote snapshots; real order execution remains hard-disabled.

## Nexora Builds 5.11–5.13 — Combined System Verification

This combined release verifies the existing strategy-to-paper lifecycle, failure handling and ledger safety. Strategy evaluation remains decision-only; risk review is separate; all fills remain simulated. It adds milestone-labelled integration tests and a source-manifest audit without adding a provider, downloading historical data, changing the trading database schema or enabling real execution.

- **5.11:** End-to-end strategy decision, separate portfolio risk review, Historical-Paper order, fill, protection, close/P&L and reconciliation.
- **5.12:** Fail-closed regressions for a disconnected Live-Paper quote source, mismatched Historical-Paper provenance, pre-decision quotes, overfills and fills after cancellation.
- **5.13:** Release/API safety contract, immutable-ledger reconciliation verification and manifest hash audit.

The three milestones are delivered in one overlay. Complete the focused tests, release audit, full backend suite and dashboard build locally before approving a single GitHub release. Historical-data acquisition/storage remains the next separate phase after this engineering verification.
"""


def fail(message: str) -> None:
    raise SystemExit(f"Nexora 5.11–5.13 apply stopped: {message}")


def run_git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode:
        fail(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def git_blob_hash(path: Path) -> str:
    return run_git("hash-object", "--", path.as_posix())


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        fail(f"expected one exact anchor for {label}; found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    if not ROOT.is_dir():
        fail("project root was not found")
    branch = run_git("branch", "--show-current")
    if branch != "main":
        fail(f"expected branch main, found {branch!r}; switch to main first")
    head = run_git("rev-parse", "HEAD")
    if head != BASELINE:
        fail(f"expected Build 5.10 baseline {BASELINE}, found {head}; pull/update local main and re-extract only if it is the agreed baseline")

    for path in RELEASE_FILES:
        if not (ROOT / path).is_file():
            fail(f"required overlay file is missing: {path.as_posix()}")
    dirty = run_git("status", "--porcelain", "--", *(path.as_posix() for path in TARGETS))
    if dirty:
        fail("a target file already has local changes; review them before applying:\n" + dirty)

    # Parse all packaged Python before changing any project source.
    for path in (TEST_PATH, AUDIT_PATH, SCRIPT_PATH):
        try:
            ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path.as_posix())
        except SyntaxError as exc:
            fail(f"packaged Python syntax failed in {path}: {exc}")

    main_source = (ROOT / MAIN_PATH).read_text(encoding="utf-8")
    readme = (ROOT / README_PATH).read_text(encoding="utf-8")
    manifest = json.loads((ROOT / MANIFEST_PATH).read_text(encoding="utf-8"))

    main_source = replace_once(main_source, 'version="5.10.0"', 'version="5.13.0"', "FastAPI version")
    main_source = replace_once(main_source, '"release": "5.10.0"', '"release": "5.13.0"', "root API release")
    readme = replace_once(readme, README_RELEASE_OLD, README_RELEASE_NEW, "README release marker")
    readme = replace_once(readme, README_EXECUTION_LINE, README_INSERT, "README combined-release insertion")

    # Complete all content and preflight validation before the first project write.
    if (manifest.get("release") != "Nexora Build 5.10.0 Mode-Aware Paper Risk Governance"
            or manifest.get("baseline_branch") != "main"):
        fail("BUILD_MANIFEST.json does not identify the current Build 5.10.0 release")
    files = manifest.get("files")
    if not isinstance(files, dict):
        fail("BUILD_MANIFEST.json file map is missing or malformed")

    (ROOT / MAIN_PATH).write_text(main_source, encoding="utf-8", newline="\n")
    (ROOT / README_PATH).write_text(readme, encoding="utf-8", newline="\n")

    manifest["release"] = RELEASE
    manifest["baseline_branch"] = "main"
    manifest["baseline_commit"] = BASELINE
    files = manifest.setdefault("files", {})
    for path in RELEASE_FILES:
        if not (ROOT / path).is_file():
            fail(f"cannot hash missing release file: {path.as_posix()}")
        files[path.as_posix()] = git_blob_hash(path)

    manifest["validation"] = {
        "overlay_python_syntax": "Updater parsed test, audit and apply scripts before source writes",
        "build_5_11_end_to_end_tests": "Must pass locally before approval",
        "build_5_12_failure_and_resilience_tests": "Must pass locally before approval",
        "build_5_13_release_and_ledger_audit_tests": "Must pass locally before approval",
        "source_manifest_audit": "Must pass locally before approval",
        "full_backend_pytest_suite": "Must pass scripts/run-tests.ps1 before approval",
        "dashboard_production_build": "Must pass scripts/run-tests.ps1 before approval",
    }
    manifest["safety"] = {
        "provider_network_requests_during_apply": 0,
        "historical_downloads": 0,
        "archive_writes_during_apply": 0,
        "paper_orders_created_by_updater": 0,
        "broker_orders_sent": 0,
        "live_trading_enabled": False,
    }
    manifest["excluded"] = [
        ".data/", ".env", ".venv/", "node_modules/", "SQLite databases",
        "AWS/FRED/broker credentials", "downloaded market data", "MT5 terminal files",
    ]

    # Validate all existing and newly added manifest entries, not only this release.
    mismatches = []
    for relative, expected in sorted(files.items()):
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or not (ROOT / path).is_file():
            mismatches.append(f"missing-or-unsafe:{relative}")
            continue
        actual = git_blob_hash(path)
        if actual != expected:
            mismatches.append(f"hash:{relative}:{expected}:{actual}")
    if mismatches:
        fail("manifest hash verification failed:\n" + "\n".join(mismatches))

    (ROOT / MANIFEST_PATH).write_text(json.dumps(manifest, indent=2) + "\n",
                                      encoding="utf-8", newline="\n")

    print("Applied Nexora Builds 5.11–5.13 Combined System Verification.")
    print("Build 5.11: full strategy -> separate risk -> paper entry/fill/protection/exit/P&L -> reconciliation test.")
    print("Build 5.12: disconnect, source/time provenance, overfill and cancel failure tests.")
    print("Build 5.13: release contract, read-only ledger verification and source-manifest audit.")
    print(f"Verified {len(files)} manifest file hashes using Git blob hashing.")
    print("No provider requests, historical downloads, archive writes, paper orders or broker orders were performed by the updater.")
    print("Next: focused tests, source audit, scripts\\run-tests.ps1, then owner review. Do not commit/push before approval.")


if __name__ == "__main__":
    main()
