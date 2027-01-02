NEXORA BUILD 5.9.0 — PAPER ENGINE RECOVERY AND RECONCILIATION

BASELINE
BalaBharath/Nexora main
918c6214e85d51e65c69c48caca3511c90e345d1

PURPOSE
Checks that persisted paper orders, fills, positions and lifecycle events agree.
Reports pending orders and open positions after restart. Saves append-only audit
reports. Does not repair or rewrite the original trade ledger.

APPLY
1. Extract this overlay into D:\Project - S, merging folders.
2. Run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-5.9.py
3. Focused validation:
   .\.venv\Scripts\python.exe -m pytest tests\test_paper_engine_reconciliation.py tests\test_order_lifecycle_reliability.py tests\test_unified_paper_engine.py tests\test_live_paper_unified_integration.py -q
4. Full validation:
   .\scripts\run-tests.ps1
5. Review all changes and manifest hashes before approval.

NEW API
POST /api/paper-engine/reconciliation/run
GET  /api/paper-engine/reconciliation/runs?limit=50
GET  /api/paper-engine/reconciliation/runs/{run_id}

NO REAL TRADING
No market data is downloaded. No provider or broker is contacted. The existing
orders/fills/positions/events are never modified by reconciliation. Live trading
remains disabled.

See docs/BUILD_5.9_PAPER_ENGINE_RECOVERY.md.
