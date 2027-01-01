NEXORA BUILD 3.5.0 — UNIFIED TRADING COCKPIT FOUNDATION
=====================================================

BASE REVISION
-------------
BalaBharath/Nexora main:
fcbc938224e6dd96593658185df575b72585c81d

WHAT THIS RELEASE ADDS
----------------------
- A dedicated Trading Cockpit page in Workspace navigation.
- One mode-aware page under the existing Live-Real / Live-Paper / Historical-Paper switch.
- Lightweight SVG candlesticks and EMA20/EMA50 visual overlays; basic RSI14 context.
- Historical Paper uses the same local OHLC archive as the existing historical-paper runner.
- Live-Paper reads completed tick-derived bars only from the currently connected MT5 provider/broker.
- Live-Paper shows research-only candidates and read-only positions, orders and fills for the selected pair/source.
- Open live-paper entries may be displayed as horizontal chart markers.
- Live-Paper data auto-refreshes read-only every 15 seconds.
- An explicit button can build completed bars from already-recorded local ticks for up to the preceding 24 hours.
- Live-Real remains locked; its chart, if data exists, is clearly labelled archived reference data.

NO NEW BACKEND ROUTES OR DEPENDENCIES
------------------------------------
The cockpit reuses the APIs already present in Build 3.4.0. No Python packages,
JavaScript packages, cloud services, paid APIs or external market downloads are
added. The bar-build action is manual and processes local recorded ticks only.
The component has no order-entry, close-position or order-edit action.

APPLY ON WINDOWS
----------------
1. Stop the Nexora backend and dashboard terminals.
2. Open PowerShell and synchronize main:

   cd "D:\Project - S"
   git switch main
   git pull --ff-only origin main
   git status --short

   The working tree must be clean before extracting the overlay.

3. Extract this ZIP into D:\Project - S, preserving folders and filenames.
4. Run the guarded updater:

   .\.venv\Scripts\python.exe .\scripts\apply-build-3.5.0.py

   The updater requires branch main and exact base commit above. It refuses
   tracked local modifications, validates all source anchors before writing,
   and is safe to rerun after a successful apply. It does not commit, push,
   create a branch or open a pull request.

VALIDATE
--------
Backend regression suite:

   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
   .\scripts\run-tests.ps1

Dashboard production build:

   cd apps\dashboard
   npm run build
   cd ..\..

Review and direct push to main:

   git status --short
   git diff --check
   git diff --stat
   git add -A
   git diff --cached --check
   git diff --cached --stat
   git status --short
   git commit -m "Build 3.5: unified read-only trading cockpit"
   git push origin main

RUNTIME CHECK
-------------
Start the backend and frontend using the existing Nexora run commands. Open
Workspace > Trading Cockpit. Check all three mode buttons:

- Historical Paper: archive candles and recent saved historical-run summaries.
- Live Paper: connect MT5, start the tick recorder from its existing control,
  collect ticks, and explicitly choose Build bars from recorded ticks. The chart
  filters rows to the connected provider ID and broker label.
- Live Real: locked message plus archived reference candles only; no real feed
  or broker execution.

IMPORTANT LIMITS
----------------
- This is the cockpit foundation, not a full TradingView clone or execution terminal.
- Historical per-trade fill markers, protective SL/TP overlays and a portfolio
  equity curve are not included in this release.
- Live Paper chart availability depends on a connected MT5 terminal, valid
  recorded ticks and completed bars. No recorder is started automatically.
- A bar's midpoint OHLC is a quote-derived research bar, not an exchange-traded
  candle. OTC broker quote provenance is retained.
- Live intelligence candidates are deterministic research heuristics, not
  calibrated probabilities or profitable strategies.
- Historical and real-mode reference candles come from the local OHLC archive;
  Live-Real never displays those candles as a real-time feed.
- `LIVE_TRADING_ENABLED` remains hard-disabled. No real order route is added.

RUNTIME DATA PRESERVATION
-------------------------
The ZIP and updater do not include or replace .env, .data, SQLite databases/WAL,
raw BI5/Parquet archives, MT5 settings, .venv, node_modules, logs, caches or
build outputs.
