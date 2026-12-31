# Nexora — Private Forex Research Platform

**Release:** Build 0.7.0 — Tick-Derived Research Engine  
**Scope:** One private user; EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD.  
**Execution:** Research and historical simulation only. Live broker feeds and real execution remain disabled.

## Build 0.7.0

Build 0.7.0 extends the Build 0.6.0 historical tick archive into a research-data pipeline:

- Corrected the BI5 timestamp-order watermark and flags exact consecutive duplicate records while retaining source rows.
- Verifies raw and normalized Parquet checksums and normalizer version before an archive day is skipped.
- Provides local-only re-normalization from retained `.bi5` files; it does not call S3.
- Aggregates validated bid/ask ticks into UTC 1m, 5m, 15m, 1h, 4h and 1d bars.
- Preserves separate bid, ask, mid and spread OHLC, observed mean spread, tick counts, quote-volume sums and source provenance.
- Stores derived Parquet day partitions and additive SQLite manifests with checksum-based rebuild control.
- Adds quote-side historical research: long entry at ask / exit at bid; short entry at bid / exit at ask; adverse slippage and separately specified additional commission.
- Adds tick-research API endpoints, Data Hub coverage and GitHub Actions checks for backend tests and dashboard build.

This is a **tick-derived bar simulator**, not a per-order tick replay, Level-2/order-book simulator or broker fill model. Only the existing EMA-trend and RSI-reversion baselines are supported. No profitability claim is made.

## Windows update

From `D:\Project - S`:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\python.exe scripts\apply-build-0.7.0.py
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\scripts\run-tests.ps1
```

The overlay deliberately excludes `.data`, `.env`, `.venv`, `node_modules`, caches and user-specific files. The updater adds the new SQLite manifest table and updates the master handoff/inventory. Existing runtime data and credentials are retained.

## Local tick archive repair — no network

Plan a bounded local re-normalization:

```powershell
.\.venv\Scripts\python.exe scripts\rebuild-forex-tick-archive.py --symbol EURUSD --start-date 2024-01-15 --end-date 2024-01-17 --plan-only
```

Remove `--plan-only` to rebuild from `.data/raw_ticks/`. This uses existing raw BI5 files and does not require AWS credentials.

## Build derived quote bars — no network

```powershell
.\.venv\Scripts\python.exe scripts\build-forex-tick-bars.py --symbol EURUSD --start-date 2024-01-15 --end-date 2024-01-17 --timeframes 1m 5m 15m 1h 4h 1d --plan-only
```

Remove `--plan-only` to aggregate local normalized Parquet ticks. Each aggregation invocation is limited to 31 calendar days; it can be repeated for successive date windows. No synthetic empty bars are invented for periods with no ticks. Daily bars are UTC calendar days, not broker rollover or New York-close Forex sessions.

## Tick research API

- `GET /api/tick-research/coverage?provider_id=dukascopy_s3`
- `GET /api/tick-research/bars?symbol=EURUSD&timeframe=1m&start_date=2024-01-15&end_date=2024-01-17`
- `POST /api/tick-research/backtests`
- `GET /api/tick-research/backtests`

Backtests may read up to 365 calendar days but are strictly capped at 10,000 derived bars. A request that would truncate the selected data is rejected. At least 60 bars are required. This allows 1d and longer-timeframe research without loading a large intraday history into memory.

## Dukascopy and broker connectivity

Dukascopy S3 remains disabled by default. Requester Pays charges may apply, AWS credentials are not included, and applicable data-use permissions must be reviewed before any download. No download happens during startup or from the Data Hub.

No MT5 broker terminal, credentials, live data, broker-specific depth, market orders, live paper feed or real execution are added in Build 0.7.0. `LIVE_TRADING_ENABLED` remains hard-disabled.

## Next milestone

Build 0.8.0 is planned for broker-terminal live market-data integration and feed-health monitoring. Broker selection, symbol mapping, demo-account setup and broker feed capabilities will be needed then; none are needed to apply Build 0.7.0.
