NEXORA BUILDS 5.2.0–5.4.0 — UNIFIED ALGORITHM + REPLAY + PAPER EXECUTION

BASELINE
BalaBharath/Nexora main
e8e9b4c8304effe4412f1681ce193244c388675d

APPLY
1. Open PowerShell in D:\Project - S.
2. Pull the coordinated release:
   git pull --ff-only origin main
3. Run focused tests:
   .\.venv\Scripts\python.exe -m pytest tests\test_unified_algorithm.py tests\test_unified_paper_engine.py tests\test_algorithm_engine_api.py tests\test_algorithm_replay.py tests\test_live_paper_unified_integration.py -q
4. Run full validation:
   .\scripts\run-tests.ps1
5. Start/restart Nexora using the existing local start scripts.
6. Open Menu -> Algorithm Engine.

NEW API ENDPOINTS
GET  /api/algorithm-engine/strategies
POST /api/algorithm-engine/evaluate
POST /api/algorithm-engine/replay
GET  /api/algorithm-engine/replays
GET  /api/algorithm-engine/replays/{run_id}
GET  /api/paper-engine/state
POST /api/paper-engine/orders
POST /api/paper-engine/orders/{order_id}/fills
POST /api/paper-engine/orders/{order_id}/cancel
POST /api/paper-engine/positions/{position_id}/protect
POST /api/paper-engine/positions/{position_id}/close

EXISTING LIVE-PAPER SCREEN
The current Live-Paper screen now creates/closes new positions through the Build 5.4 shared paper ledger. Pre-existing legacy positions remain visible and closeable.

WHAT THIS RELEASE DOES NOT DO
- No historical downloads.
- No new provider connections.
- No real trading or broker-order route.
- No claim of strategy profitability.
- No automatic five-year backfill.
- No automatic strategy freeze.
- No migration of old historical simulations or old archive files.

The Algorithm Engine uses deterministic, versioned baseline strategies.
Replay uses complete existing local bid/ask tick-bar archives only and is limited to 365 days per request.
Historical-Paper and Live-Paper use the same new order/position/fill/event ledger.
All new orders and fills are simulations only.

See docs\BUILDS_5.2_TO_5.4_UNIFIED_ENGINE.md.
