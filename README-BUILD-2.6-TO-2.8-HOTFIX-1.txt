NEXORA BUILDS 2.6.0–2.8.0 — HOTFIX 1
====================================

This hotfix repairs two issues reported during the first local validation.

1. APPLY-SCRIPT README RELEASE-LINE GUARD
   The root README is already labelled Build 2.5.0. The original updater
   incorrectly expected a Build 2.2.0 line and aborted before writing any
   patched project files. The repaired updater accepts the current release
   line using a strict single-line match and updates it to Build 2.8.0.

2. UTC DAILY-LOSS TEST FIXTURE
   The original circuit-breaker test used a fixed 2026-12-31 event date.
   Once UTC moved to 2027-01-01, the loss was no longer a current-day loss.
   The test now creates its event and policy baseline on the current UTC day.
   Product circuit-breaker logic is unchanged.

APPLY HOTFIX
------------
1. Extract this ZIP into D:\Project - S.
2. Choose Replace for these two existing files when Windows asks:
     scripts\apply-build-2.6-to-2.8.py
     tests\test_paper_circuit_breakers.py
3. Confirm the current branch is main and HEAD is the expected Build 2.5.0
   base commit:
     8f9c3c4b3aaff6f29239c40f03a7a2da6444c402
4. Re-run the combined release updater:
     .\.venv\Scripts\python.exe .\scripts\apply-build-2.6-to-2.8.py

The original release ZIP's other 18 files should already be extracted. Do not
re-extract the full original release ZIP; doing so would overwrite this hotfix.

VALIDATE
--------
.\.venv\Scripts\python.exe -m pytest -q tests\test_paper_protection.py tests\test_paper_circuit_breakers.py tests\test_paper_currency_exposure.py tests\test_paper_risk_controls_api.py
.\scripts\run-tests.ps1
cd apps\dashboard
npm run build
cd ..\..

Only after every test and the dashboard build passes should the changes be
committed and pushed directly to main. Do not create a branch or pull request.

No .env, .data, SQLite runtime databases, .venv, node_modules, MT5 settings,
market archives, credentials or live broker order routes are included.
LIVE_TRADING_ENABLED remains hard-disabled.
