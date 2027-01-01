# Nexora Build 4.4.0 — Resumable Historical Data Pipeline

## Purpose

Build 4.4.0 adds a single bounded orchestration command for the historical Forex price-data stages already present in Nexora. It composes the existing Dukascopy daily-tick downloader, immutable BI5/Parquet archive, tick-derived UTC timeframe bars and optional point-in-time (PIT) mid-OHLC preparation.

It is a data-ingestion and preparation milestone. It does **not** replace the Build 4.0 Historical-Paper trade engine or prove that every historical trade path is already using the strict PIT/quote-side archive. A later integration milestone must connect Historical-Paper execution to the selected point-in-time dataset and realistic bid/ask fills before this can be called an end-to-end historical-to-live-paper system.

## Added

- `apps/api/app/services/data_pipeline.py`: validated date-range planning, inclusive chunking, sequential orchestration, explicit provider gates, safe PIT chunk sizing and per-run JSON reports.
- `scripts/run-forex-data-pipeline.py`: one command for a complete date-range plan or execution. All seven active Forex pairs are selected by default.
- `tests/test_data_pipeline.py`: tests chunk boundaries, PIT size limits, all-pair plans, acknowledgements, local-only runs and integrated orchestration with mocked providers.
- Added `30m` to the canonical timeframe registry, historical tick-bar aggregation, tick-research endpoints and PIT-import API validation.

## Pipeline behaviour

1. The default command prints a plan only. It performs no provider request and does not write archive data.
2. `--execute` performs local timeframe-bar generation from data already in `.data`.
3. `--execute --download` first downloads missing historical daily tick objects using the existing Dukascopy adapter. It requires both explicit command-line acknowledgements and both local `.env` gates.
4. The downloader, normalizer and bar builder are run in bounded chunks (at most 31 calendar days), pair by pair. Existing completed day manifests and verified derived-bar manifests are reused on reruns.
5. `--prepare-pit` optionally imports prepared mid-price OHLC bars into the append-only PIT candle archive. The pipeline further splits 1m PIT batches to remain under the existing 10,000-bar-per-pair limit.
6. Each actual run writes a JSON report under `.data/pipeline_runs/`. The report contains configuration, per-stage statuses, warnings/errors and output counts. Runtime reports are not part of Git or the ZIP.

## Commands (PowerShell, project root)

Plan a historical window for all seven pairs and all supported tick-derived timeframes:

```powershell
.\.venv\Scripts\python.exe .\scripts\run-forex-data-pipeline.py --start-date 2024-01-01 --end-date 2024-01-31
```

Build timeframe bars from data already present locally (no provider requests):

```powershell
.\.venv\Scripts\python.exe .\scripts\run-forex-data-pipeline.py --start-date 2024-01-01 --end-date 2024-01-31 --execute
```

Download missing history, then build timeframes (only after confirming data rights, AWS charges and storage capacity):

```powershell
.\.venv\Scripts\python.exe .\scripts\run-forex-data-pipeline.py --start-date 2024-01-01 --end-date 2024-01-31 --execute --download --acknowledge-requester-pays --confirm-data-rights --acknowledge-storage-risk
```

Also prepare PIT mid-OHLC records:

```powershell
.\.venv\Scripts\python.exe .\scripts\run-forex-data-pipeline.py --start-date 2024-01-01 --end-date 2024-01-31 --execute --download --prepare-pit --acknowledge-requester-pays --confirm-data-rights --acknowledge-storage-risk
```

Choose a smaller universe or timeframe set with `--symbols EURUSD GBPUSD` and `--timeframes 5m 15m 30m 1h`. The full selected date range can exceed 31 days; the orchestrator divides it into bounded subranges. A range cannot exceed 36,525 calendar days.

## Provider/API requirements

No new market-data API key is introduced by this build.

- Historical prices: the existing Dukascopy S3 adapter uses the AWS credential chain (for example, a local AWS CLI profile). It accesses a Requester Pays bucket. AWS request/data-transfer charges may apply. The two existing `.env` gates must be set locally after rights review:
  - `NEXORA_DUKASCOPY_S3_ENABLED=true`
  - `NEXORA_DUKASCOPY_DATA_TERMS_CONFIRMED=true`
- The CLI also requires `--acknowledge-requester-pays` and `--confirm-data-rights` on the same command. These flags do not create a licence or waive provider terms.
- `--acknowledge-storage-risk` is required for every download because derived bars and temporary processing files add storage beyond the raw+Parquet sample estimate. The pipeline also refuses to start when a complete sample estimate is at least 95% of reported free disk space.
- Do not send AWS credentials, `.env`, or account details in chat or commit them to Git.
- MT5 is the separate broker-specific live feed. It is not needed to download historical data and does not become part of the Dukascopy history source.
- FRED's API key is optional for macroeconomic observations and is not required for price-history ingestion. GDELT news discovery does not require a user API key in the existing integration.

Before a bulk download, inspect the feed-specific data licence and AWS pricing. Dukascopy's published general website terms state personal/non-commercial-use restrictions absent written agreement; that page may not itself be the licence governing the S3 historical feed, so confirm the actual feed terms rather than assuming commercial reuse is permitted.

## Timeframe and archive semantics

- Stored tick-derived UTC bars: `1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d`.
- Raw BI5 is retained unchanged. Normalized Parquet records retain individual ticks and validation status. Derived bars use valid quotes only; invalid/out-of-order/duplicate records are not silently converted into valid quotes.
- Bid, ask, mid and spread OHLC are preserved in the quote-side tick-bar archive. Source quote-volume fields must not be represented as consolidated traded volume or order-book depth.
- Weekend/holiday files may legitimately be absent. `NO_DATA`, `NO_TICKS` and `FAILED` are distinct states; a completed download window does not imply continuous market coverage.
- All archive identities are provider-scoped. Do not merge Dukascopy and MT5 broker quotes into one supposedly global price series.

## Critical PIT limitation

The existing PIT candle importer stores **mid-price OHLC**, not bid/ask execution prices. Its `source_available_at` is reconstructed as completed bar close plus the selected delay; `observed_at` is the actual Nexora import time. This is not proof that Nexora observed the data at that historical moment. Keep quote-side tick bars as the spread-aware research source. A later Historical-Paper integration must use strict as-of visibility for prices and news, preserve revision identity, and model entry/exit at available bid/ask quotes. Do not describe the optional PIT import alone as a completed trading replay.

## Safety and resource boundaries

- Provider requests occur only with `--execute --download` plus both local gates and both explicit acknowledgement flags.
- Plan mode makes zero network requests. Local bar/PIT preparation makes zero provider requests.
- Processing is serial and chunked to avoid large in-memory batches on the 8 GB machine.
- Size preflight uses only completed archive samples on this machine. If no sample exists for a selected pair, the estimate is explicitly unknown and the user must acknowledge storage risk. This is not a precise billing or disk forecast.
- No strategy training, trade replay, Live-Paper order placement or Live-Real execution is performed by this build. `LIVE_TRADING_ENABLED` remains hard-disabled.
- Existing `.data` and `.env` are not included in the ZIP. They are not deleted or rewritten by the updater.

## Apply and verify

1. Extract the ZIP into `D:\Project - S`, preserving `.data` and `.env`.
2. Run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\python.exe .\scripts\apply-build-4.4.0.py
.\.venv\Scripts\python.exe -m pytest
cd apps\dashboard
npm run build
cd ..\..
```

3. Start with the one-month plan-only command and inspect the date chunks, storage estimate, pair list and timeframes.
4. Do not download until the data-use terms, AWS Requester Pays charges and local disk capacity have been reviewed.
5. Run a small historical window for one pair first. Confirm daily raw/Parquet manifests and generated bar coverage before scaling up.
6. Inspect `.data/pipeline_runs/<run_id>.json` and the existing Data Hub coverage.
7. Run `git diff --check`, inspect staged files, and ensure `.data`, `.env`, `.venv`, `node_modules` and caches are not staged. Commit/push directly to `main` only after local tests and manual checks.

The ZIP was generated from the current public `main` baseline `c859a7b97fe7822653f47150754566bc2387be49`. The user's full local pytest suite, Vite build, AWS permissions/data-rights review, actual provider download and MT5 terminal workflow have not been run in this preparation environment.
