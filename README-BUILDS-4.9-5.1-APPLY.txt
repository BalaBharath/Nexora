NEXORA BUILDS 4.9.0–5.1.0 — RESEARCH FOUNDATION

BASELINE
BalaBharath/Nexora main
6748f0017aeda3cad65d7221bd6e352641849074

APPLY
1. Extract this ZIP into D:\Project - S and allow matching source files to merge/overwrite.
2. Open PowerShell in D:\Project - S.
3. Run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-5.1.0.py
4. Run focused tests:
   .\.venv\Scripts\python.exe -m pytest tests\test_research_protocol.py -q
5. Run full validation:
   .\scripts\run-tests.ps1

NEW WEBSITE PAGE
Menu -> Research Protocol

NEW API ENDPOINTS
GET  /api/research-protocol/provider-readiness
GET  /api/research-protocol/five-year-plan?start_date=2022-01-01&end_date=2026-12-31
POST /api/research-protocol/multi-timeframe-confluence

WHAT THIS RELEASE DOES NOT DO
- No historical or live market data is downloaded.
- No API credentials or .env files are included.
- Provider readiness is a local setup inventory, not a connectivity/data guarantee.
- No strategy is claimed profitable.
- No paper orders or broker orders are submitted.
- Real broker execution remains disabled.

FIVE-YEAR POLICY
Years 1-2: development and parameter selection.
From the beginning of year 3 through the end of the selected history: locked out-of-sample testing.
Any algorithm/parameter change after viewing the out-of-sample result invalidates that test period for the changed version.
Only after full data-quality and out-of-sample review do we move to explicitly armed Live-Paper.

See docs\BUILD_4.9_TO_5.1_RESEARCH_FOUNDATION.md.
