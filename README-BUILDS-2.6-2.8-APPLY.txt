NEXORA BUILDS 2.6.0–2.8.0 — COMBINED OVERLAY
===========================================

BASE
----
Repository: BalaBharath/Nexora
Branch: main
Expected base commit:
8f9c3c4b3aaff6f29239c40f03a7a2da6444c402

RELEASE CONTENT
---------------
2.6.0 — Persisted live-paper stop-loss/take-profit levels and user-triggered
        quote checks. A crossed level invokes the existing simulated close path.
2.7.0 — Optional daily realized-loss and realized drawdown circuit breakers,
        using close-time USD-converted P&L and blocking new paper entries.
2.8.0 — Read-only multi-currency exposure using fresh active-broker quotes.

APPLY ON WINDOWS — DIRECT MAIN WORKFLOW
---------------------------------------
1. Confirm the local main branch is synchronized and the working tree is clean:

   cd "D:\Project - S"
   git switch main
   git pull --ff-only
   git status --short
   git log -1 --oneline

   Expected commit: 8f9c3c4 (Build 2.5.0).
   Do not create a feature branch. This project uses direct commits to main.

2. Extract the ZIP into D:\Project - S, preserving folders. Merge/replace only
   the named overlay files. Existing .env/.data/database files are not in ZIP.

3. Run the exact-base, main-only updater:

   .\.venv\Scripts\python.exe .\scripts\apply-build-2.6-to-2.8.py

4. Run focused tests, then the complete backend suite and dashboard build:

   .\.venv\Scripts\python.exe -m pytest -q tests\test_paper_protection.py tests\test_paper_circuit_breakers.py tests\test_paper_currency_exposure.py tests\test_paper_risk_controls_api.py
   .\scripts\run-tests.ps1
   cd apps\dashboard
   npm run build
   cd ..\..

5. Inspect and commit directly to main only after validation:

   git diff --check
   git status --short
   git diff --stat
   git add -- README.md apps/api/README.md apps/api/app/main.py apps/api/app/services/live_paper.py apps/api/app/services/portfolio_risk.py apps/api/app/services/paper_protection.py apps/api/app/services/paper_circuit_breakers.py apps/api/app/services/paper_currency_exposure.py apps/api/app/api/paper_protection.py apps/api/app/api/paper_circuit_breakers.py apps/api/app/api/paper_currency_exposure.py apps/dashboard/src/DataHub.tsx apps/dashboard/src/PaperProtectionPanel.tsx apps/dashboard/src/PaperCircuitBreakerPanel.tsx apps/dashboard/src/PaperCurrencyExposurePanel.tsx pyproject.toml docs/BUILD_2.6.0_HANDOFF.txt docs/BUILD_2.7.0_HANDOFF.txt docs/BUILD_2.8.0_HANDOFF.txt docs/BUILD_2.6_TO_2.8.0_INVENTORY.txt docs/IMPLEMENTATION_STATUS.md docs/SAFETY_AND_LIMITS.md docs/FILE_AND_FUNCTION_INVENTORY.md tests/test_paper_protection.py tests/test_paper_circuit_breakers.py tests/test_paper_currency_exposure.py tests/test_paper_risk_controls_api.py scripts/apply-build-2.6-to-2.8.py README-BUILDS-2.6-2.8-APPLY.txt NEXORA-BUILD-2.6-2.8-MANIFEST.txt
   git add -- "Everything about project/Everythign about Project.txt"
   git diff --cached --check
   git commit -m "Builds 2.6-2.8: paper protection and portfolio risk controls"
   git push origin main

   Do not include .env, .data, .venv, node_modules, SQLite/WAL files, market
   archives, credentials, or local runtime logs. No pull request is needed.

BEHAVIOUR / SAFETY NOTES
------------------------
- Protective checks are user-triggered; there is no background monitor.
- If a level is crossed, the existing close path re-reads a fresh quote; the
  simulated fill may differ from the configured threshold due to polling gaps,
  spread, slippage and price gaps.
- Circuit breakers are optional until configured. They count only new live-paper
  closes after the active baseline. Unrealized P&L, margin and financing are
  excluded. A close with unavailable USD conversion is recorded and blocks new
  entries until the operator explicitly resets the baseline after review.
- Exposure totals require all needed fresh quotes. Partial totals are withheld.
- Historical-paper and real broker accounts are outside these controls.
- No provider download or broker-account read is performed by this overlay.
- LIVE_TRADING_ENABLED remains hard-disabled.

VALIDATION DISCLOSURE
---------------------
The updater compiles the new Python modules and patched Python entry points
before applying changes. Run the listed tests and production dashboard build on
the Nexora Windows machine before committing. GitHub Actions must pass after
the direct push to main.
