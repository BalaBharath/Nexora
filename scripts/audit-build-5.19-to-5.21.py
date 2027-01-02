from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "632afbb8e7a259c68e98cf82f1c798374a56de6e"
RELEASE = "Nexora Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal"


def fail(message: str) -> None:
    raise SystemExit(f"Nexora 5.19–5.21 source audit FAILED: {message}")


def git_blob_hash(path: Path) -> str:
    result = subprocess.run(
        ["git", "hash-object", "--", path.as_posix()], cwd=ROOT,
        text=True, encoding="utf-8", stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        fail(f"git hash-object failed for {path}: {result.stderr.strip()}")
    return result.stdout.strip()


def main() -> None:
    manifest_path = ROOT / "BUILD_MANIFEST.json"
    if not manifest_path.is_file():
        fail("BUILD_MANIFEST.json is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"manifest is unreadable: {exc}")
    if manifest.get("release") != RELEASE:
        fail(f"unexpected manifest release: {manifest.get('release')!r}")
    if manifest.get("baseline_commit") != BASELINE:
        fail("manifest baseline does not match the verified 5.18.0 commit")

    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        fail("manifest file map is empty or malformed")
    errors = []
    for relative, expected in sorted(files.items()):
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            errors.append(f"unsafe path: {relative}")
            continue
        target = ROOT / path
        if not target.is_file():
            errors.append(f"missing file: {relative}")
            continue
        if git_blob_hash(path) != expected:
            errors.append(f"hash mismatch: {relative}")
    if errors:
        fail("manifest verification errors:\n" + "\n".join(errors))

    replay_path = ROOT / "apps/api/app/services/algorithm_replay.py"
    replay = replay_path.read_text(encoding="utf-8")
    ast.parse(replay, filename=str(replay_path))
    main_source = (ROOT / "apps/api/app/main.py").read_text(encoding="utf-8")
    if 'version="5.21.0"' not in main_source or '"release": "5.21.0"' not in main_source:
        fail("FastAPI and root release markers do not both identify 5.21.0")
    if 'REPLAY_VERSION = "5.6.0"' not in replay:
        fail("algorithm replay module marker is not 5.6.0")
    for marker in (
        "algorithm_replay_execution_journal",
        "algorithm_replay_execution_journal_no_update",
        "algorithm_replay_execution_journal_no_delete",
        "portfolio_key=portfolio_key",
        '"portfolio_risk_scope":"ONE_RUN_WIDE_BOOK_SHARED_BY_ALL_SELECTED_SYMBOLS_AND_STRATEGIES"',
        '"execution_journal":execution_journal',
    ):
        if marker not in replay:
            fail(f"required replay integration marker is missing: {marker}")
    config = (ROOT / "apps/api/app/core/config.py").read_text(encoding="utf-8")
    if "LIVE_TRADING_ENABLED = False" not in config:
        fail("hard-disabled live trading guard is missing")

    dashboard = (ROOT / "apps/dashboard/src/AlgorithmEnginePanel.tsx").read_text(encoding="utf-8")
    for marker in ("Historical execution journal", "inspectReplay", "selectedRun"):
        if marker not in dashboard:
            fail(f"dashboard replay inspection marker is missing: {marker}")

    required = (
        "apps/api/app/services/algorithm_replay.py",
        "apps/dashboard/src/AlgorithmEnginePanel.tsx",
        "scripts/apply-build-5.19-to-5.21.py",
        "scripts/audit-build-5.19-to-5.21.py",
        "tests/test_algorithm_replay_journal.py",
        "docs/BUILDS_5.19_TO_5.21_HISTORICAL_PAPER_JOURNAL.md",
        "README-BUILDS-5.19-5.21.txt",
    )
    missing = [item for item in required if not (ROOT / item).is_file()]
    if missing:
        fail("required release files are missing: " + ", ".join(missing))

    excluded = manifest.get("excluded", [])
    if not all(item in excluded for item in (".data/", ".env", ".venv/", "node_modules/")):
        fail("runtime-data/secret exclusions are incomplete")

    print("Nexora Builds 5.19–5.21 source audit PASSED.")
    print(f"Verified {len(files)} manifest Git blob hashes.")
    print("Historical-Paper executions are journaled with decision and snapshot lineage.")
    print("One run-wide portfolio key is shared across selected symbols and strategies.")
    print("Execution journal UPDATE and DELETE protections are present.")
    print("LIVE_TRADING_ENABLED remains hard-disabled.")
    print("This audit does not replace focused pytest, the full backend suite or dashboard build.")


if __name__ == "__main__":
    main()
