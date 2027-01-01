NEXORA BUILDS 2.6.0–2.8.0 — HOTFIX 2
===================================

Cause
-----
Build 2.7 adds the optional circuit-breaker policy query to the existing
portfolio entry preflight. The old tests/test_portfolio_risk.py fake SQLite
connection only implemented fetchall() and returned open-position rows for
all SQL statements. The circuit-breaker policy reader uses fetchone() and
queries a different table. This caused three regression tests to fail before
the concentration assertions could run.

Fix
---
Update the test double to implement fetchone() and fetchall(), and return an
empty policy result for live_paper_risk_policy. The fake connection continues
to return its supplied rows for the live_paper_positions query. This represents
an unconfigured circuit-breaker policy, matching the original test intent.

No production application code is changed by this hotfix.

Apply
-----
1. Extract this ZIP into D:\Project - S.
2. From PowerShell at the project root, run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-2.6-to-2.8-hotfix-2.py
3. Run the focused regression:
   .\.venv\Scripts\python.exe -m pytest -q tests\test_portfolio_risk.py
4. Run the full suite:
   .\scripts\run-tests.ps1
5. Do not push until all tests pass.

The updater requires the current branch to be main, checks the exact old test
fixture before modifying anything, compiles the patched file, writes atomically,
and is idempotent. It modifies only tests/test_portfolio_risk.py.

Git workflow
------------
After all tests pass, commit and push directly to main. No feature branch and
no pull request.
