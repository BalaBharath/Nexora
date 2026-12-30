# Multi-Market Quant — Local Research & Paper Platform

**Build:** 0.1.0 | **Mode:** local research / simulated paper only

This is a runnable software foundation, not a profitable strategy or a live trading bot. It contains a FastAPI backend, React dashboard, SQLite event archive, CSV market-data import, multi-timeframe feature calculations, baseline strategy candidates, candidate competition, deterministic risk veto, cost-aware OHLC backtesting, simple paper positions, research experiment records, replay metadata, tests and an agent observability catalogue.

## Requirements

- Python 3.11 or newer.
- Node.js 22.12 or newer (the setup script checks this before npm installation).
- Internet access during setup to install Python and npm packages.

## First run (Windows PowerShell)

1. Extract this ZIP directly into `D:\Project - S` (or your chosen project root). Allow Windows to replace files when updating an existing copy. The ZIP contains no `.env`, secrets, virtual environment, `node_modules`, runtime database or user datasets.
2. Open PowerShell in the extracted project root.
3. Run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup-windows.ps1
```

4. Start both services:

```powershell
.\scripts\start-local.ps1
```

The API is at `http://127.0.0.1:8000`; interactive API docs at `http://127.0.0.1:8000/docs`; dashboard at `http://127.0.0.1:5173`.

To run checks: `.\scripts\run-tests.ps1`. To stop services, close the two PowerShell windows opened by the start script.

## What to try

- Open **Overview**; click **Load demo dataset** to add synthetic bars to the local database.
- Open **Market Monitor** to inspect instrument coverage and indicator summaries.
- Open **Opportunity Board**; **Run market scan** evaluates all instruments with the included baseline strategies and records both qualified and rejected candidates.
- Open **Agent Observatory** to see which modules are implemented, partial or research-only.
- Open **Backtest & Paper** to run a cost-aware historical simulation or create a simulated paper order from a manually selected candidate. Paper fills are intentionally simplified.
- Open **News & Events** to record a manually sourced event. No third-party news feed is connected.

## Data import format

CSV columns: `timestamp, open, high, low, close`; optional `volume, symbol, timeframe, source`. Validated raw uploads are retained under `.data/raw_imports/` and normalized bars are stored in SQLite. Timestamps should be ISO-8601. All stored timestamps are normalised to UTC. Example files are in `data/demo/`. Import through the dashboard or `POST /api/data/import-csv` with multipart file and query parameters `symbol` and `timeframe`.

## Important boundaries

- Only synthetic demo bars are bundled. A demo set is not a market feed and must never be treated as evidence of strategy performance.
- No live provider is selected or connected. Provider adapters are interfaces/placeholders only.
- No live order adapter or live-trading endpoint exists. Do not add broker credentials to this build.
- The included strategies are transparent research baselines (EMA trend and RSI mean-reversion), not validated strategies.
- Risk defaults are conservative engineering guardrails for the simulator, not personalised or production risk settings.
- Paper fills use bar-based assumptions; they do not reproduce exchange queue position, order-book depth, real latency or partial-fill dynamics.
- The event archive records observations, events and decisions even when no trade is made. Historical replay is read-only and does not create new paper orders.
- The agent catalogue distinguishes implemented code from proposed research work. A named agent is not an autonomous AI model.
- Research lab endpoints store experiment metadata and candidate model records; they do not train RL, meta-RL or neural networks. GPU is not needed to run this package.
- Research symbol `XAUUSD` is only a reference label. It is not a statement that a particular product or venue is available or permissible to trade. Any future venue/instrument mapping requires current legal, broker and contract checks for India.

## Runtime locations

The application writes user data beneath `.data/` in this project root (SQLite DB, imported datasets and runtime logs). This directory is ignored by Git and omitted from future update ZIPs. Keep it in place between software updates if you want to preserve your local paper/research history. Do not delete `.data/` unless you intentionally want to reset that local history.

## Hardware

Designed to start as one Python process plus one frontend dev server. It is deliberately lightweight for an 8 GB RAM laptop. Do not run large tick-data jobs or GPU experiments on this machine. No GPU is required for dashboard, event storage, baseline indicators, OHLC backtests or paper simulation.

## Documentation

- `docs/ARCHITECTURE.md` — module design and event flow.
- `docs/SAFETY_AND_LIMITS.md` — execution and model boundaries.
- `docs/DATA_FORMAT.md` — import, time and archive contracts.
- `docs/IMPLEMENTATION_STATUS.md` — implemented vs deferred functionality.
- `docs/FILE_AND_FUNCTION_INVENTORY.md` — generated file/function inventory.
- `Everything about project/Everythign about Project.txt` — authoritative project handoff record (TXT only).

## Version and updates

This ZIP is intended to be extracted into the existing project root and overwritten file-by-file when prompted. It intentionally does not make backups. The master TXT documents each release, changed files, function inventory, known limitations and the exact update procedure.
