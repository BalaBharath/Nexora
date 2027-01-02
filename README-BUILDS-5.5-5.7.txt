NEXORA BUILDS 5.5.0–5.7.0 — UNIFIED LIVE-PAPER RISK AND PROTECTION

BASELINE
BalaBharath/Nexora main
29ac845e8543ea6ae03a96c5940cc4f92bbf7b0a

SCOPE
5.5 — Currency exposure across legacy + unified Live-Paper ledgers.
5.6 — Append-only realized risk events for every unified Live-Paper exit fill, including partial exits; common daily-loss/drawdown circuit breaker. A partially filled entry cannot resume after its position is reduced; cancel the remainder first.
5.7 — Explicit protection monitor checks shared-ledger Live-Paper positions as well as legacy protected positions.

NO .DATA OR .ENV REQUIRED
The implementation and fixtures use source code and temporary test databases. Keep your local .data archives, .env credentials and SQLite databases untouched. They are not in this ZIP.

APPLY
1. Extract this ZIP into D:\Project - S, preserving the folder paths.
2. Open PowerShell in D:\Project - S.
3. Run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-5.5-to-5.7.py
4. Run focused regression tests:
   .\.venv\Scripts\python.exe -m pytest tests\test_unified_paper_risk.py tests\test_unified_realized_risk.py tests\test_unified_protection_monitor.py tests\test_paper_currency_exposure.py tests\test_paper_circuit_breakers.py tests\test_paper_protection_monitor.py tests\test_unified_paper_engine.py -q
5. Run full verification:
   .\scripts\run-tests.ps1
6. Review the local diff and test output. Do not push until the owner approves the verified changes.

SAFETY
- No historical data downloads or archive rewrites.
- No broker orders or real execution.
- Historical-Paper risk is isolated from Live-Paper circuit breakers.
- Exposure aggregates are withheld when quotes or provider attribution are incomplete.
- The protection monitor remains opt-in and stopped by default.

DOCUMENTATION
See docs\BUILDS_5.5_TO_5.7_PORTFOLIO_RISK.md and docs\DEVELOPMENT_WORKFLOW.md.
