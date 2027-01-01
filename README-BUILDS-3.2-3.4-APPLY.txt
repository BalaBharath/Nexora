NEXORA BUILDS 3.2.0–3.4.0 — RISK RELIABILITY, CONTRACT MODEL & HISTORICAL RISK CONTROLS
======================================================================================

BASE REVISION
-------------
BalaBharath/Nexora main:
f3438af3c96c20178160629dd8bbe0ce405f07bb

RELEASES
--------
Build 3.2.0 — Quote reliability and audit history
- Read-only inspection of the most recent active-broker recorded tick for all
  seven configured Forex pairs.
- Classifies each as FRESH, STALE, INVALID, MISSING or DISCONNECTED.
- Explicit audit snapshots are stored append-only in local SQLite.
- Does not connect MT5 or start/stop the recorder. Separately, the protection
  monitor fails closed into PAUSED_ERROR after a failed sweep or unexpected
  worker exception; the operator must inspect the cause and manually rearm.

Build 3.3.0 — Offline contract and margin estimator
- Manual broker contract size, minimum lot, lot step, leverage, reference price,
  quote-to-USD conversion and account assumptions.
- Rounds requested volume down to the configured lot step.
- Estimates base units, USD notional, margin, free margin and margin usage.
- No broker metadata or account balance is read; no order is created.

Build 3.4.0 — Historical Paper risk controls
- Optional risk-budget sizing from risk percentage / stop distance, capped by
  the existing per-entry capital-allocation percentage.
- OHLC stop-loss and take-profit checks.
- Daily realized-loss and realized drawdown entry blocks.
- OHLC rows are validated for finite positive prices, candle consistency and
  strictly increasing timestamps before a risk-mode simulation is accepted.
- Per-pair results use abstract units; the summary drawdown is the worst
  individual pair, not a combined portfolio equity curve.
- If both stop and target are touched in one OHLC bar, stop-loss is assumed
  first. Gaps and intrabar path are not reconstructed.
- Risk controls are OFF by default to preserve the existing historical replay.

FREE / LOCAL
------------
No paid APIs, cloud services, GPU, external provider account, new Python
package or market-data download is required. The package uses existing Nexora
Python and dashboard dependencies only.

APPLY ON WINDOWS
---------------
1. Ensure main is clean and synchronized with origin/main.
2. Expected HEAD must equal the base revision above.
3. Extract this ZIP into D:\Project - S, preserving included paths.
4. Run in PowerShell:

   cd "D:\Project - S"
   .\.venv\Scripts\python.exe .\scripts\apply-build-3.2-to-3.4.py

The updater requires the main branch, exact base commit and no tracked local
changes. It validates source anchors and Python syntax before writing. It does
not create branches, commits, pushes or pull requests. A repeat run after a
successful apply but before commit is safely detected.

VALIDATE
--------
Focused tests:

   .\.venv\Scripts\python.exe -m pytest -q tests\test_paper_risk_reliability.py tests\test_contract_margin.py tests\test_historical_risk_controls.py tests\test_risk_controls_api.py tests\test_paper_protection_monitor_safety.py

Full backend tests and dashboard production build:

   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
   .\scripts\run-tests.ps1
   cd apps\dashboard
   npm run build
   cd ..\..

GIT WORKFLOW
------------
After all tests pass, review `git status --short`, stage the listed build files,
commit directly on main and push `origin main`. Do not create a branch or PR.

IMPORTANT LIMITS
----------------
- Quote health inspection is observational. The monitor independently pauses fail-closed on any failed sweep/worker error and requires operator review plus manual rearm.
- Contract specifications and FX conversion are manually entered and must be
  verified against the broker's current contract page.
- Historical risk-mode outputs are abstract simulation-capital units, not USD,
  broker account currency or quote-currency P&L. Contract/pip conversion is not modeled.
- Historical risk checks use OHLC bars, not ticks or order-book reconstruction.
- The daily-loss and drawdown checks block later entries; they do not forcibly
  liquidate an open position.
- No live account read or broker order route is added. LIVE_TRADING_ENABLED
  remains hard-disabled.

RUNTIME DATA PRESERVATION
-------------------------
The overlay does not include or replace .env, .data, SQLite databases/WAL,
raw BI5, Parquet archives, MT5 settings, .venv, node_modules, caches, logs or
build outputs.
