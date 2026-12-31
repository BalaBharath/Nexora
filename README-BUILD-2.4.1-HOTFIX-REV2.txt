NEXORA BUILD 2.4.1 — PAPER ENTRY HOTFIX (REVISION 2)

Purpose
Fix the disconnected-MT5 paper-entry HTTP 409 regression and restore the portfolio risk guard.

Known cause
create_live_paper_order() attempted _quote(conn, symbol, *preferred_source) before checking whether
preferred_source was None. The resulting TypeError was mapped by the API route to HTTP 409. The service
also contained duplicate quote retrieval and a commented-out portfolio risk check.

Apply
1. Extract this ZIP into the Nexora project root: D:\Project - S
2. Confirm the active Git branch is:
   fix/build-2.3-2.4-regressions-20261231
3. Run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-2.4.1-hotfix.py

The script is idempotent, refuses unexpected branches/source layouts, compiles the patched Python module,
and writes the target file atomically. It changes only apps/api/app/services/live_paper.py.

Verify
.\.venv\Scripts\python.exe -m pytest -q tests\test_live_intelligence.py::test_live_readiness_and_snapshot_routes_report_actual_disconnected_state
.\.venv\Scripts\python.exe -m pytest -q -k paper_order_idempotency_and_quote_staleness
.\scripts\run-tests.ps1

Do not push until all tests pass and the branch diff is reviewed. This hotfix does not enable real trading.
