NEXORA COMBINED BUILDS 3.8.0–4.3.0 — ONE ZIP / ONE INSTALL
===========================================================

BASE REVISION
-------------
BalaBharath/Nexora main:
c45fd654bf66b96c39c38fda2a6f57de5cb1df5d

WHAT IS IN THIS PACKAGE
-----------------------
- Build 3.8.0: deterministic strategy council with inspectable specialist votes.
- Build 3.9.0: persistent, default-OFF global paper automation controls.
- Build 4.0.0: local-history coverage inspector, per-trade replay and per-pair equity/drawdown.
- Build 4.1.0: explicitly armed, single-process automated Live-Paper worker.
- Build 4.2.0: idempotency, fail-closed worker pause, audit and read-only recovery.
- Build 4.3.0: persistent paper-forward evidence report and minimum-sample gates.
- New Automation Center dashboard page and API routes.
- Updated master handoff, product spec, safety notes, implementation status and inventory appendix.

HISTORICAL DATA
---------------
A useful historical dataset is required. Historical replay reads only existing
local OHLC rows from `.data` and the current archive. It does not download data.
For each selected pair/timeframe/range, at least 60 valid timestamped bars are
required. The Automation Center can inspect local coverage before replay. Use the
existing Data Hub CSV import or separately-approved archive acquisition workflow.
This package does not download historical data. Synthetic demo data is not
performance evidence.

APPLY ON WINDOWS
----------------
1. Stop Nexora backend and dashboard terminals.
2. Open PowerShell:

   cd "D:\Project - S"
   git switch main
   git pull --ff-only origin main
   git rev-parse HEAD
   git status --short

   Confirm the exact base SHA above and a clean tracked working tree.

3. Extract this ZIP into `D:\Project - S`, preserving folders.
4. Run the guarded updater:

   .\.venv\Scripts\python.exe .\scripts\apply-build-3.8-to-4.3.py

   The updater requires branch `main` and the exact base revision. It validates
   all expected source anchors before writing, stages updates via temporary
   files, removes its temporary `overlay` payload after success, and is safe to
   rerun. It does not commit, push, create branches or PRs.

VALIDATE
--------
Focused new tests:

   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
   python -m pytest -q tests\test_strategy_council.py tests\test_automation_store.py tests\test_historical_trade_replay.py tests\test_paper_automation.py tests\test_paper_recovery.py tests\test_paper_forward_validation.py

Full backend suite:

   .\scripts\run-tests.ps1

Dashboard production build:

   cd apps\dashboard
   npm run build
   cd ..\..

REVIEW AND PUSH DIRECTLY TO MAIN
--------------------------------
After all tests/builds pass:

   git status --short
   git diff --check
   git add -A
   git diff --cached --check
   git diff --cached --stat
   git status --short
   git commit -m "Build 3.8-4.3: strategy council, paper automation and validation"
   git push origin main

AUTOMATION ARMING REQUIREMENTS
------------------------------
- Controls are OFF by default.
- The existing realized daily-loss/drawdown paper circuit breaker must be
  configured and enabled before the worker can start.
- Connect MT5, record fresh valid quotes and build completed 1m bars first.
- Save `enabled=true`, then separately press Arm paper automation.
- The existing protection monitor is a separate process-local worker. When
  automated positions get SL/TP protection, this release starts that monitor
  as part of the explicitly armed paper workflow. After an API restart, arming
  automation can re-arm the monitor for existing protected positions from the
  same active broker when monitor cost/interval settings match. It does not
  auto-start at application launch.
- Stop new automated entries separately. Stopping entries does not stop the
  protection monitor for already-open protected paper positions. The worker is
  bound to the broker/provider used when armed; changing source or disconnecting
  pauses new entries and requires review/re-arm.
- If the worker or protection monitor enters PAUSED_ERROR, review its event
  history and run reconciliation. Do not repeatedly restart without review.
- One local API process is supported; multi-worker deployments are not
  coordinated.

SAFETY BOUNDARIES
-----------------
No new paid APIs, cloud services, network market downloads or packages are
introduced. No broker account data, balance or credentials are read. The new
worker can create only simulated fills through the existing Live-Paper ledger.
Historical and forward metrics are research diagnostics, not profitability
proof. Per-pair historical P&L is quote-currency-specific; forward normalized
metrics are not account equity. `LIVE_TRADING_ENABLED` remains hard-disabled.
No real execution route is added.
