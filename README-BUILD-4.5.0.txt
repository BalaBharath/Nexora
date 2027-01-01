NEXORA BUILD 4.5.0 — HISTORICAL DATA QUALITY GATE

PURPOSE
Read-only integrity audit for the historical Forex tick archive and derived tick bars.
Checks SQLite daily manifests against local raw BI5, normalized tick Parquet and
bid/ask/mid/spread timeframe Parquet. Reports missing weekdays separately from
expected weekends, NO_DATA, NO_TICKS and FAILED sessions.

APPLY (from D:\Project - S, after extracting this ZIP)
  .\.venv\Scripts\python.exe .\scripts\apply-build-4.5.0.py

VERIFY
  .\.venv\Scripts\python.exe -m pytest tests\test_data_quality.py -q
  .\.venv\Scripts\python.exe -m pytest -q
  cd apps\dashboard; npm run build; cd ..\..

RUN A SMALL AUDIT
  .\.venv\Scripts\python.exe .\scripts\audit-forex-data-quality.py --start-date 2024-01-01 --end-date 2024-01-31 --symbols EURUSD --timeframes 1m 5m 15m 30m 1h 4h 1d

API
  GET /api/data-ops/quality?start_date=2024-01-01&end_date=2024-01-31&symbols=EURUSD&timeframes=1m,5m,15m,30m,1h,4h,1d

NOTES
- The audit opens SQLite in mode=ro and is local-only/read-only. No provider calls, downloads, repairs,
  data/database writes or broker execution occur. The existing database must exist; the CLI does not initialize it.
- SHA-256 format is always checked. Checksums are verified by default; --skip-checksums skips file hashing but
  still checks path safety, file existence, Parquet schemas, values and manifests.
- A single audit is limited to 31 calendar days. Run adjacent windows separately
  for longer ranges; the command does not alter the archive.
- READY means the selected files/manifests passed the configured integrity checks.
  It does not prove complete market coverage, historical public availability,
  a profitable strategy, or readiness for real-money execution.
- Dukascopy download rights/costs remain a separate decision. This build does not
  enable downloads. Real broker execution remains hard-disabled.
