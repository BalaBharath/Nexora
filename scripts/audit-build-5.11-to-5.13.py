from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_RELEASE = "Nexora Builds 5.11–5.13 Combined System Verification"
EXPECTED_BASELINE = "453f533c42e5c475cebc12c6e32bd8677a17fee5"


def fail(message: str) -> None:
    raise SystemExit(f"Nexora 5.11–5.13 audit FAILED: {message}")


def git_blob_hash(path: Path) -> str:
    result = subprocess.run(
        ["git", "hash-object", "--", path.as_posix()],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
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
        fail(f"unexpected manifest release: {manifest.get('release')!r}")
    if manifest.get("baseline_commit") != EXPECTED_BASELINE:
        fail("manifest baseline does not match the verified 5.10.0 commit")

    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        fail("manifest file map is empty or malformed")

    failures = []
    for relative, expected in sorted(files.items()):
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            failures.append(f"unsafe manifest path: {relative}")
            continue
        target = ROOT / path
        if not target.is_file():
            failures.append(f"missing: {relative}")
            continue
        actual = git_blob_hash(path)
        if actual != expected:
            failures.append(f"hash mismatch: {relative}")
    if failures:
        fail("manifest verification errors:\n" + "\n".join(failures))

    config = (ROOT / "apps/api/app/core/config.py").read_text(encoding="utf-8")
    if "LIVE_TRADING_ENABLED = False" not in config:
        fail("the hard-disabled LIVE_TRADING_ENABLED = False guard was not found")

    main_source = (ROOT / "apps/api/app/main.py").read_text(encoding="utf-8")
    if 'version="5.13.0"' not in main_source or '"release": "5.13.0"' not in main_source:
        fail("FastAPI/root release markers do not both identify 5.13.0")

    required = (
        "tests/test_build_5_11_to_5_13.py",
        "docs/BUILDS_5.11_TO_5.13_COMBINED_VERIFICATION.md",
        "scripts/apply-build-5.11-to-5.13.py",
        "scripts/audit-build-5.11-to-5.13.py",
    )
    missing = [item for item in required if not (ROOT / item).is_file()]
    if missing:
        fail("required release files are missing: " + ", ".join(missing))

    print("Nexora Builds 5.11–5.13 source audit PASSED.")
    print(f"Verified {len(files)} Git blob hashes from BUILD_MANIFEST.json.")
    print("FastAPI and root release markers both identify 5.13.0.")
    print("LIVE_TRADING_ENABLED remains hard-disabled.")
    print("This source audit does not replace the focused tests, full pytest suite or dashboard build.")


if __name__ == "__main__":
    main()
