NEXORA BUILD 4.4.0 — RESUMABLE HISTORICAL DATA PIPELINE

BASELINE
Current GitHub main commit:
c859a7b97fe7822653f47150754566bc2387be49

APPLY
1. Extract this ZIP into D:\Project - S, replacing matching source files.
2. Run:
   Set-ExecutionPolicy -Scope Process Bypass
   .\.venv\Scripts\python.exe .\scripts\apply-build-4.4.0.py
3. Verify:
   .\.venv\Scripts\python.exe -m pytest
   cd apps\dashboard
   npm run build
   cd ..\..

START WITH PLAN ONLY (NO NETWORK)
.\.venv\Scripts\python.exe .\scripts\run-forex-data-pipeline.py --start-date 2024-01-01 --end-date 2024-01-31

LOCAL BAR GENERATION (NO PROVIDER NETWORK)
.\.venv\Scripts\python.exe .\scripts\run-forex-data-pipeline.py --start-date 2024-01-01 --end-date 2024-01-31 --execute

EXPLICIT HISTORICAL DOWNLOAD (AFTER DATA-RIGHTS / COST / STORAGE REVIEW)
.\.venv\Scripts\python.exe .\scripts\run-forex-data-pipeline.py --start-date 2024-01-01 --end-date 2024-01-31 --execute --download --acknowledge-requester-pays --confirm-data-rights --acknowledge-storage-risk

OPTIONAL PIT PREPARATION
Add --prepare-pit to the download command. PIT candles are mid-price OHLC only; quote-side tick bars retain bid/ask fields.

IMPORTANT
- No new market-data API key is required by this build.
- Dukascopy S3 uses AWS credentials via the local AWS credential chain and is Requester Pays. It remains disabled unless the two existing NEXORA_DUKASCOPY_* .env flags are enabled and command-line acknowledgements are supplied.
- Do not paste credentials or .env into chat or Git.
- The archive remains provider-scoped; Dukascopy history and MT5 broker live quotes must not be blended.
- Weekend/holiday no-data days are reported distinctly from failures.
- All selected pairs are processed serially in chunks no longer than 31 days. 1m PIT imports use smaller chunks to stay below the 10,000-bar-per-pair guard.
- Existing .data and .env are excluded and preserved.
- This is a data ingestion/preparation build, not yet the complete PIT quote-side Historical-Paper execution engine. Live-Paper parity and Live-Real are not enabled. Real execution remains hard-disabled.

See docs/BUILD_4.4.0_DATA_PIPELINE.md for full design, limitations and validation instructions.
