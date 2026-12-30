# Build 0.6.0 — implementation status

## Implemented in this release

- Active seven-pair Forex registry retained.
- Provider interface and Dukascopy S3 daily BI5 transport implemented behind explicit disabled-by-default settings.
- AWS credential resolution delegated to boto3's standard credential chain; secrets are not stored in Nexora source files.
- Requester Pays is explicitly included on S3 requests.
- Daily date-window ingestion with a 31-day per-pair hard limit, a three-day CLI default, retries, atomic raw downloads and per-day idempotent manifests.
- Raw LZMA BI5 files retained under `.data/raw_ticks/`.
- Streaming record decoder and bounded PyArrow batches; normalized Parquet day partitions under `.data/ticks/`.
- UTC timestamp normalization, pair-specific price scaling, source bid/ask volume fields and per-record validation status.
- SQLite day manifest records source key, ETag, hashes, paths, counts, date coverage and errors.
- API endpoints for provider configuration state and seven-pair tick coverage.
- Data Hub tick-archive coverage table.
- Existing `.data` and `.env` are preserved by the updater.

## Existing capabilities retained

- Forex-only registry, OHLC CSV import, OHLC data-quality reports and local SQLite archive.
- Basic currency strength, rolling pair correlations, EMA/RSI baselines, OHLC backtesting and historical paper replay.
- Existing dashboard and agent run catalogue.

## Important limitations

- The Dukascopy adapter is implemented but disabled by default. User must review applicable data-use terms and AWS Requester Pays charges, configure AWS credentials outside the repository, then explicitly enable local `.env` flags and pass command-line acknowledgements.
- S3 availability for each pair/date must be checked by actual small-range tests. The adapter does not assume complete historical coverage.
- Build 0.6.0 does not automatically download the archive and does not verify data-use permission on the user's behalf.
- Tick data is archived but not yet consumed by the existing backtester or strategies. Current backtests remain OHLC-based.
- Tick-derived 1m/5m/15m/1h/4h/daily bid/ask/mid/spread bars are not yet generated.
- Provider market-book depth is not available from this historical adapter. Stored bid/ask quote-volume fields are not L2 depth.
- MT5 live feed, feed health/failover, FRED, GDELT, economic calendar, advanced ML/RL models and real execution remain future work.
- Live paper mode remains paused until a real provider feed is implemented and validated. Live-real trading remains disabled.

## Verification boundary

The release includes offline decoder, Parquet, manifest and API tests. Provider network access and AWS credential validity require a user-side, explicitly acknowledged integration test. No live market data or profitability claim is included.
