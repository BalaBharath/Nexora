from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_RELEASE = "Nexora Builds 5.14–5.18 — Historical Archive Readiness Software"
EXPECTED_BASELINE = "a8d49c4f2c5e5d262b8bed9c5a3232c98f2d7e13"


def fail(message: str) -> None:
    raise SystemExit(f"Nexora 5.14–5.18 source audit FAILED: {message}")


def git_blob_hash(path: Path) -> str:
    result = subprocess.run(
        ["git", "hash-object", "--", path.as_posix()],
        cwd=ROOT, text=True, encoding="utf-8",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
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

    if manifest.get("release") != EXPECTED_RELEASE:
        fail(f"unexpected release: {manifest.get('release')!r}")
    if manifest.get("baseline_commit") != EXPECTED_BASELINE:
        fail("manifest baseline does not match the verified 5.13.0 commit")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        fail("manifest file map is empty or malformed")

    errors = []
    for relative, expected in sorted(files.items()):
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            errors.append(f"unsafe manifest path: {relative}")
            continue
        target = ROOT / path
        if not target.is_file():
            errors.append(f"missing: {relative}")
            continue
        actual = git_blob_hash(path)
        if actual != expected:
            errors.append(f"hash mismatch: {relative}")
    if errors:
        fail("manifest errors:\n" + "\n".join(errors))

    config = (ROOT / "apps/api/app/core/config.py").read_text(encoding="utf-8")
    if "LIVE_TRADING_ENABLED = False" not in config:
        fail("hard-disabled live trading guard is missing")
    main_source = (ROOT / "apps/api/app/main.py").read_text(encoding="utf-8")
    if 'version="5.18.0"' not in main_source or '"release": "5.18.0"' not in main_source:
        fail("FastAPI and root release markers do not both identify 5.18.0")
    api_source = (ROOT / "apps/api/app/api/data_operations.py").read_text(encoding="utf-8")
    if '@router.get("/readiness-plan")' not in api_source:
        fail("readiness-plan API route is missing")

    service_path = ROOT / "apps/api/app/services/archive_readiness.py"
    service_source = service_path.read_text(encoding="utf-8")
    tree = ast.parse(service_source, filename=str(service_path))
    forbidden_imports = {"boto3", "requests", "httpx", "MetaTrader5"}
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    if imported & forbidden_imports:
        fail("readiness service contains a provider/network client import")
    for marker in ("download_daily_file(", "ingest_dukascopy_range(", "build_tick_bars_range("):
        if marker in service_source:
            fail(f"readiness service unexpectedly references a mutating data operation: {marker}")

    required = (
        "apps/api/app/services/archive_readiness.py",
        "scripts/audit-forex-archive-range.py",
        "scripts/audit-build-5.14-to-5.18.py",
        "scripts/apply-build-5.14-to-5.18.py",
        "tests/test_archive_readiness.py",
        "docs/BUILDS_5.14_TO_5.18_ARCHIVE_READINESS.md",
        "docs/SOFTWARE_COMPLETION_BEFORE_FINAL_DATA.md",
        "README-BUILDS-5.14-5.18.txt",
    )
    missing = [item for item in required if not (ROOT / item).is_file()]
    if missing:
        fail("required release files are missing: " + ", ".join(missing))

    print("Nexora Builds 5.14–5.18 source audit PASSED.")
    print(f"Verified {len(files)} manifest Git blob hashes.")
    print("FastAPI and root release markers both identify 5.18.0.")
    print("LIVE_TRADING_ENABLED remains hard-disabled.")
    print("The readiness service contains no provider client or mutating ingestion call.")
    print("This audit does not replace pytest, the full backend suite or dashboard production build.")


if __name__ == "__main__":
    main()
