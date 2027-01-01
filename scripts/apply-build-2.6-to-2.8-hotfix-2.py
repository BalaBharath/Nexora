#!/usr/bin/env python3
"""Safely update the Build 2.3 portfolio-risk test double for Build 2.7 integration."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

TARGET = Path("tests/test_portfolio_risk.py")
MARKER = "# Nexora Build 2.6–2.8 Hotfix 2: SQLite policy-query-aware test double."
OLD = '''class FakeResult:
    def __init__(self, rows):
        self._rows = rows
    def fetchall(self):
        return self._rows


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows
    def execute(self, *_args):
        return FakeResult(self.rows)
'''
NEW = '''class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, *_args):
        # The Build 2.7 circuit-breaker integration reads its optional policy
        # separately from the open-position query. This fixture has no policy.
        if "live_paper_risk_policy" in sql:
            return FakeResult([])
        return FakeResult(self.rows)


'''+MARKER+'''
'''


def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 1


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        return fail("Run this script from the Nexora project root; .git was not found.")
    try:
        branch = subprocess.run(
            ["git", "-C", str(root), "branch", "--show-current"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        return fail(f"Could not determine the current Git branch: {exc}")
    if branch != "main":
        return fail(f"Expected branch 'main', found '{branch}'. No files changed.")

    target = root / TARGET
    if not target.is_file():
        return fail(f"Expected test file not found: {TARGET.as_posix()}")
    original = target.read_text(encoding="utf-8")
    if MARKER in original:
        print("Already applied: SQLite policy-query-aware test double is present. No files changed.")
        return 0
    if original.count(OLD) != 1:
        return fail("Expected exact legacy FakeResult/FakeConnection fixture was not found once. No files changed.")
    updated = original.replace(OLD, NEW, 1)
    try:
        compile(updated, str(target), "exec")
    except SyntaxError as exc:
        return fail(f"Patched test file did not compile. No files changed: {exc}")

    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=target.parent,
            prefix=target.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            handle.write(updated)
            temp_name = handle.name
        os.replace(temp_name, target)
    except OSError as exc:
        if temp_name:
            try:
                Path(temp_name).unlink(missing_ok=True)
            except OSError:
                pass
        return fail(f"Could not safely update {TARGET.as_posix()}: {exc}")

    print("Applied Build 2.6–2.8 Hotfix 2 successfully.")
    print("Updated: tests/test_portfolio_risk.py")
    print("- Fake SQLite results now implement both fetchone() and fetchall().")
    print("- The fake connection returns no configured circuit-breaker policy by default.")
    print("- Production service code and runtime data were not modified.")
    print("Run the full backend suite again before committing to main.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
