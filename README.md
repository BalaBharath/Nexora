# Nexora — Forex Research and Autonomous Trading Platform

**Current release:** Build 0.6.0 — Historical tick archive foundation.  
**User model:** One private user.  
**Execution safety:** Historical OHLC research and a disabled-by-default historical tick adapter; live broker feed and real execution remain disabled.

## Active market universe

Nexora currently includes seven major Forex research pairs only: EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF and NZD/USD. Other asset classes remain deferred. Existing legacy database rows are retained for audit/history and are excluded from active Forex views.

## Build 0.6.0 — Historical tick foundation

- Provider interface with a Dukascopy S3 historical adapter using the documented daily `.bi5` object layout.
- Resumable day-by-day ingestion with atomic raw-file writes, SHA-256 checksums, ETag and SQLite manifests.
- Streaming LZMA decode in bounded batches and compressed Parquet output; no whole-history load into RAM.
- UTC millisecond event timestamps, separate bid/ask prices, and provider-labelled ask/bid volume fields in millions of base currency units.
- Validation status retained per record. Crossed/invalid quotes are preserved and flagged, not silently removed.
- Data Hub tick-coverage panel and read-only provider readiness endpoint.
- Historical OHLC import/backtest remains unchanged. This release does not yet run tick-aware strategies or synthesize bars from ticks.

Dukascopy's current S3 export is Requester Pays and requires AWS credentials with access to `eu-west-1`. The release does not include credentials and does not initiate downloads by default. Review data-use terms, AWS billing and data retention rights before enabling it. The S3 adapter is a historical data transport, not an order-book feed or live feed.

## Data layout

- Raw compressed provider objects: `.data/raw_ticks/dukascopy_s3/<PAIR>/<YYYY>/<MM>/<DD>_ticks.bi5`
- Normalized Parquet: `.data/ticks/provider=dukascopy_s3/symbol=<PAIR>/year=<YYYY>/month=<MM>/day=<DD>/part-00000.parquet`
- Ingestion manifest and provenance: `.data/quant_local.sqlite3` table `historical_tick_days`

The manifest is idempotent by provider, pair and day. Completed days are skipped when both raw and Parquet files remain present. A partially completed day can resume from an already downloaded raw file.

## Windows setup

From `D:\Project - S`:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\python.exe scripts\apply-build-0.6.0.py
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\scripts\run-tests.ps1
```

The updater only creates the new SQLite manifest table and appends the release note to the master handoff. It does not delete or replace `.data` or `.env`.

Backend: `http://127.0.0.1:8000/docs`  
Dashboard: `http://127.0.0.1:5173`

## Check the plan without connecting to S3

```powershell
python scripts\download-forex-ticks.py --symbol EURUSD --start-date 2024-01-15 --end-date 2024-01-17 --plan-only
```

## Optional historical S3 access — do not enable until reviewed

Dukascopy's documentation describes S3 bucket `cfg-public-proper-wallaby` in `eu-west-1`, with Requester Pays. AWS credentials are resolved through boto3's standard AWS credential chain. Configure an AWS CLI profile outside the repository, or use standard AWS environment variables; never place access keys in Git or chat.

After reviewing the provider's applicable data-use terms and AWS charges, a user may explicitly set these in their local `.env`:

```env
NEXORA_DUKASCOPY_S3_ENABLED=true
NEXORA_DUKASCOPY_DATA_TERMS_CONFIRMED=true
DUKASCOPY_S3_BUCKET=cfg-public-proper-wallaby
DUKASCOPY_S3_REGION=eu-west-1
AWS_PROFILE=your-local-profile
```

Then test a deliberately small window (at most 31 calendar days per invocation):

```powershell
python scripts\download-forex-ticks.py --symbol EURUSD --start-date 2024-01-15 --end-date 2024-01-17 --max-days 3 --acknowledge-requester-pays --confirm-data-rights
```

The two command-line acknowledgements are required in addition to the `.env` flags. `--all-pairs` works only with an explicit, bounded date range and still obeys the 31-day limit per pair. `--list-instruments` also makes a Requester Pays S3 request.

## API endpoints added

- `GET /api/ticks/provider-status` — configuration state, no credential disclosure and no network check.
- `GET /api/ticks/coverage` — seven-pair daily manifest summary.

Downloads are CLI-managed so a long network operation does not block the FastAPI request worker. No background job runner is introduced in this release.

## Not implemented by Build 0.6.0

- MT5 live feed, market-book capture, feed failover or broker execution.
- Historical Level-2/depth reconstruction or a consolidated global Forex order book.
- Tick-aware backtesting, intraday tick-to-bar aggregation or tick-driven strategy evaluation.
- FRED/GDELT/economic-calendar ingestion and advanced ML/RL strategy models.
- Live-paper or live-real trading. Real execution remains disabled.

Synthetic demo CSVs remain software fixtures only and must not be used as real historical data or for profitability claims.
