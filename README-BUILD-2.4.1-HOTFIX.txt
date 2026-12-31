NEXORA BUILD 2.4.1 — PAPER ENTRY VALIDATION HOTFIX

Purpose
-------
Fixes the disconnected-MT5 paper-entry response and restores the Build 2.3
portfolio risk governor in the live paper-entry path.

Root cause confirmed from the supplied diagnostic output
--------------------------------------------------------
apps/api/app/api/live_research.py already maps ValueError to HTTP 400.
However, apps/api/app/services/live_paper.py called:
    _quote(conn, symbol, *preferred_source)
before checking whether preferred_source was None. When MT5 is disconnected,
expanding None raises TypeError. The route catches that generic Exception and
returns HTTP 409. The intended disconnected-adapter ValueError is never reached.

The same local function also had the risk-governor block commented out and
contained two _quote calls. This hotfix puts the adapter guard first, obtains
one fresh quote, restores evaluate_paper_entry, and only then proceeds to fill
calculation and order/position/fill insertion.

Apply
-----
1. Extract this ZIP into the Nexora project root: D:\Project - S
   (merge/extract files; do not extract into an extra nested folder).
2. Confirm the fix branch is active:
       git branch --show-current
   Expected:
       fix/build-2.3-2.4-regressions-20261231
3. Run:
       .\.venv\Scripts\python.exe .\scripts\apply-build-2.4.1-hotfix.py

The script only changes apps/api/app/services/live_paper.py. It checks the
branch and exact expected source block, compiles the patched source before
writing, and is safe to run again. It does not touch .env, .data, .venv,
node_modules, SQLite databases, or user data. It does not create backups or
commit/push anything.

Verification
------------
Run the disconnected-adapter regression:
       .\.venv\Scripts\python.exe -m pytest -q tests\test_live_intelligence.py::test_live_readiness_and_snapshot_routes_report_actual_disconnected_state

Run the quote/idempotency regression:
       .\.venv\Scripts\python.exe -m pytest -q -k paper_order_idempotency_and_quote_staleness

Then run the full suite:
       .\scripts\run-tests.ps1

Expected outcome: all tests pass. The existing Starlette/httpx deprecation
warning may remain; it is unrelated to these failures.

Do not push or merge until the full suite passes and the branch diff is reviewed.
