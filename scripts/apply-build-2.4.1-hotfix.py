#!/usr/bin/env python3
"""Apply Nexora Build 2.4.1 hotfix revision 2 safely and idempotently."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED_BRANCH = "fix/build-2.3-2.4-regressions-20261231"
TARGET_REL = Path("apps/api/app/services/live_paper.py")
FUNCTION_MARKER = "def create_live_paper_order("
REPLAY_RETURN = (
    '            return {"order": dict(previous), "position": dict(position), '
    '"replayed": True, "simulated": True}'
)
REFERENCE_LINE = '        reference = quote["ask"] if side == "LONG" else quote["bid"]'
RISK_IMPORT = "from .portfolio_risk import evaluate_paper_entry"
FIX_MARKER = "# Nexora 2.4.1 hotfix: connection and quote validation precede portfolio risk."
DISCONNECTED_MESSAGE = (
    '            raise ValueError("The MT5 live market-data adapter is disconnected. '
    'Connect MT5 before creating a live paper fill.")'
)

CANONICAL_BLOCK = '''        if preferred_source is None:
            raise ValueError("The MT5 live market-data adapter is disconnected. Connect MT5 before creating a live paper fill.")

        # Nexora 2.4.1 hotfix: connection and quote validation precede portfolio risk.
        # A disconnected adapter or stale quote is rejected before risk preflight.
        quote = _quote(conn, symbol, *preferred_source)

        risk = evaluate_paper_entry(symbol=symbol, side=side, quantity_units=quantity, conn=conn)
        if not risk["approved"]:
            raise ValueError("Paper entry rejected by portfolio risk governor: " + "; ".join(risk["reasons"]))

        reference = quote["ask"] if side == "LONG" else quote["bid"]'''


def fail(message: str, code: int = 1) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return code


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

    if branch != EXPECTED_BRANCH:
        return fail(f"Wrong branch '{branch}'. Expected '{EXPECTED_BRANCH}'. No files changed.")

    target = root / TARGET_REL
    if not target.is_file():
        return fail(f"Expected file not found: {TARGET_REL.as_posix()}")

    original = target.read_text(encoding="utf-8")
    if RISK_IMPORT not in original:
        return fail("Portfolio-risk import is missing. Source is not the expected Build 2.3–2.4 version.")

    func_start = original.find(FUNCTION_MARKER)
    if func_start < 0 or original.find(FUNCTION_MARKER, func_start + 1) >= 0:
        return fail("Expected exactly one create_live_paper_order() function. No files changed.")

    if FIX_MARKER in original:
        # Recheck invariants rather than trusting a marker alone.
        function_text = original[func_start:]
        quote_count = function_text.split("\n\ndef ", 1)[0].count("quote = _quote(conn, symbol, *preferred_source)")
        if quote_count == 1 and CANONICAL_BLOCK.splitlines()[0] in function_text:
            print("Already applied: Build 2.4.1 revision 2 is present. No files changed.")
            return 0
        return fail("Hotfix marker exists but function invariants do not match. No files changed.")

    func_text = original[func_start:]
    function_end = func_text.find("\n\ndef ", 1)
    if function_end < 0:
        function_end = len(func_text)
    function_body = func_text[:function_end]

    if function_body.count(REPLAY_RETURN) != 1:
        return fail("Could not identify the unique idempotency-replay return anchor. No files changed.")
    if function_body.count(REFERENCE_LINE) != 1:
        return fail("Could not identify the unique quote reference anchor. No files changed.")

    replay_pos = function_body.find(REPLAY_RETURN)
    block_start = function_body.find("\n", replay_pos) + 1
    reference_pos = function_body.find(REFERENCE_LINE)
    if block_start <= 0 or reference_pos <= block_start:
        return fail("Unexpected create_live_paper_order() layout. No files changed.")

    old_middle = function_body[block_start:reference_pos]
    # Require evidence of the known faulty layout before replacing anything.
    if "preferred_source is None" not in old_middle or "_quote(conn, symbol, *preferred_source)" not in old_middle:
        return fail("The target section does not contain the known disconnected-source bug. No files changed.")
    if "evaluate_paper_entry" not in old_middle:
        return fail("The expected portfolio-risk integration is missing from the target section. No files changed.")

    new_function_body = function_body[:block_start] + CANONICAL_BLOCK + function_body[reference_pos + len(REFERENCE_LINE):]
    updated_func_text = new_function_body + func_text[function_end:]
    updated = original[:func_start] + updated_func_text

    # Validate that the patched function has exactly one quote lookup and active risk guard,
    # with connection validation before quote lookup and quote validation before risk check.
    check_func = updated[func_start:]
    check_end = check_func.find("\n\ndef ", 1)
    if check_end >= 0:
        check_func = check_func[:check_end]
    checks = [
        check_func.count("quote = _quote(conn, symbol, *preferred_source)") == 1,
        check_func.count("risk = evaluate_paper_entry(") == 1,
        check_func.count('if not risk["approved"]:') == 1,
        check_func.count("if preferred_source is None:") == 1,
        check_func.find("if preferred_source is None:") < check_func.find("quote = _quote(conn, symbol, *preferred_source)"),
        check_func.find("quote = _quote(conn, symbol, *preferred_source)") < check_func.find("risk = evaluate_paper_entry("),
        check_func.find("risk = evaluate_paper_entry(") < check_func.find(REFERENCE_LINE),
    ]
    if not all(checks):
        return fail("Post-patch structural validation failed. No files changed.")

    try:
        compile(updated, str(target), "exec")
    except SyntaxError as exc:
        return fail(f"Patched Python did not compile. No files changed: {exc}")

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
        return fail(f"Could not safely write the patched file: {exc}")

    print("Applied Nexora Build 2.4.1 hotfix revision 2 successfully.")
    print("Updated: apps/api/app/services/live_paper.py")
    print("- Checks MT5 connection before unpacking the active source tuple.")
    print("- Retrieves and validates the quote exactly once.")
    print("- Restores the portfolio risk governor after quote validation.")
    print("- Preserves idempotency handling and all database/configuration files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
