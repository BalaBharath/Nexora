NEXORA BUILDS 2.9.0–3.1.0 — MANAGED PAPER PROTECTION MONITORING
============================================================

BASE REVISION
-------------
BalaBharath/Nexora main:
3882e3390b1e82846068e4289775615c5fa9527d

RELEASE CONTENTS
----------------
Build 2.9.0 — Batch protection sweep
- One explicit API/dashboard action checks all open positions with ACTIVE
  protective levels.
- A per-position error does not suppress other results.

Build 3.0.0 — Explicitly armed monitor
- A process-local worker checks all ACTIVE protections at a selected 1–60
  second interval.
- Starting requires a connected MT5 source, at least one ACTIVE protection,
  and explicit exit slippage/commission assumptions.
- The monitor is OFF by default and never starts at application startup.

Build 3.1.0 — Monitor lifecycle and visibility
- One worker per API process; manual batch sweeps serialize with monitor sweeps.
- Status includes run/check/trigger/error counters, start time and last run.
- The monitor stops before MT5 disconnect and during API shutdown.
- It does not survive an API restart; the operator must arm it again.
- Dashboard provides start/stop, batch-check and status controls.

APPLY ON WINDOWS
----------------
1. Confirm local main is clean and synchronized with origin/main.
2. Expected HEAD must be the exact base revision listed above.
3. Extract this ZIP into D:\Project - S, preserving the included paths.
4. From PowerShell:

   cd "D:\Project - S"
   .\.venv\Scripts\python.exe .\scripts\apply-build-2.9-to-3.1.py

The updater refuses any branch other than main and any unexpected base
revision. It validates all source anchors and compiles changed Python in
memory before writing. It is idempotent and does not make Git commits/pushes.

VALIDATE
--------
Focused tests:

   .\.venv\Scripts\python.exe -m pytest -q tests\test_paper_protection_monitor.py tests\test_paper_protection_monitor_api.py

Full backend suite and dashboard production build:

   .\scripts\run-tests.ps1
   cd apps\dashboard
   npm run build
   cd ..\..

API ROUTES
----------
POST /api/risk/protection/check-all
GET  /api/risk/protection/monitor
POST /api/risk/protection/monitor/start
POST /api/risk/protection/monitor/stop

SAFETY BOUNDARIES
-----------------
- All checks and exits operate on the simulated live-paper ledger only.
- The monitor uses the latest recorded active-broker quote; it is not an
  exchange-grade lossless stream or broker-side stop order.
- LONG protection uses bid; SHORT protection uses ask. The existing paper
  close method re-reads a fresh quote and applies the explicit cost assumptions.
- Polling gaps, recorder gaps, stale quotes and price gaps can delay detection
  or cause worse simulated fills. A fill at the protection level is not
  guaranteed.
- Monitor state is process-local, not persisted. API restart stops it.
- Multiple API worker processes are not coordinated; use the existing
  single-process local development setup.
- No market downloads, MT5 account reads, credentials, broker orders or
  real execution are introduced. LIVE_TRADING_ENABLED remains hard-disabled.

RUNTIME DATA PRESERVATION
-------------------------
The overlay does not include or replace .env, .data, SQLite databases/WAL,
raw BI5, Parquet archives, MT5 settings, .venv, node_modules, caches or logs.
