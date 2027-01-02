NEXORA BUILD 5.10.0 — MODE-AWARE PAPER RISK GOVERNANCE

BASELINE
BalaBharath/Nexora main
4b4d41ac074f7bb2de8b805e6c545c85eefc12e0

APPLY
1. Extract the overlay into D:\Project - S, merging folders.
2. Confirm local main is at the baseline SHA.
3. Run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-5.10.py
4. Run focused tests:
   .\.venv\Scripts\python.exe -m pytest tests\test_paper_mode_risk.py tests\test_portfolio_risk.py tests\test_unified_paper_risk.py tests\test_unified_paper_engine.py tests\test_algorithm_replay.py tests\test_historical_risk_controls.py -q
5. Run full validation:
   .\scripts\run-tests.ps1
6. Review the full local diff and manifest hashes. Do not commit/push until owner approval.

NEW API
GET /api/paper-engine/risk?mode=LIVE_PAPER
GET /api/paper-engine/risk?mode=HISTORICAL_PAPER&portfolio_key=default

RISK SCOPE
Live-Paper retains its account-wide five-position / one-per-pair guard and configured realized-loss/drawdown breaker.
Historical-Paper gains the same five-position / one-per-pair slot limits within each isolated portfolio_key. Different historical books do not block one another. Historical OHLC daily-loss and drawdown checks remain in their existing simulator.

SAFETY
No data downloads, archive writes, paper orders, broker orders, credential files, .env, .data, databases or virtual environments are included. LIVE_REAL remains disabled.

See docs\BUILDS_5.10_MODE_AWARE_RISK.md.
