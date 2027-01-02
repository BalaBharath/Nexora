NEXORA BUILD 5.8.0 — ORDER LIFECYCLE RELIABILITY

Baseline main commit:
5ab46dc1eecf888dd7d31cead1b53421d99b4f42

Overlay contents:
- scripts/apply-build-5.8.py
- tests/test_order_lifecycle_reliability.py
- docs/BUILDS_5.8_ORDER_LIFECYCLE.md

Apply:
1. Extract the ZIP into D:\Project - S, merging folders.
2. Confirm the working tree is clean and HEAD is the stated baseline.
3. Run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-5.8.py
4. Run focused tests:
   .\.venv\Scripts\python.exe -m pytest tests\test_order_lifecycle_reliability.py tests\test_unified_paper_engine.py tests\test_live_paper_unified_integration.py -q
5. Run the complete validation:
   .\scripts\run-tests.ps1

Do not commit or push until tests, dashboard build, manifest audit and final local review pass and the owner approves.
No .env, .data, database, credentials, market archives or broker integration files are included.
