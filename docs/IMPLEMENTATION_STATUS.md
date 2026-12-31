# Nexora implementation status — Build 0.7.0

## Implemented foundations

- Seven-pair Forex registry and provider-neutral historical tick protocol.
- Dukascopy S3 daily BI5 adapter, disabled by default and gated by local settings plus explicit command-line acknowledgements.
- Raw BI5 retention, checksums, per-day SQLite manifests, bounded streaming normalization and compressed Parquet storage.
- Normalizer v2 with UTC millisecond event times, monotonic ordering watermark, consecutive duplicate flagging, pair-specific price divisors and retained invalid-record states.
- Archive freshness validation using raw checksum, Parquet checksum and normalizer version.
- Local re-normalization from retained BI5 files, with no provider network request.
- UTC bid/ask/mid/spread OHLC bars for 1m, 5m, 15m, 1h, 4h and 1d; derived day-level Parquet and SQLite provenance manifests.
- Read-only tick-bar coverage and bar preview endpoints.
- Quote-side historical research using prior completed mid-price bars and next-bar quote-side simulated fills. Slippage is adverse; additional commission is separately configurable.
- Existing OHLC archive, OHLC backtester, historical paper and Forex Data Hub retained.
- GitHub Actions workflow for backend pytest and dashboard production build on main pushes and pull requests.

## Explicit limitations

- Dukascopy S3 is not activated by this release. Data rights, AWS Requester Pays billing and credentials require user review/configuration. No download occurs automatically.
- S3 pair/date availability and remote object integrity must be verified through a separately authorized small-range test.
- Historical tick volumes are provider quote-volume fields, not global traded volume or Level-2 depth.
- Tick-derived bars use UTC buckets; daily bars are UTC calendar days, not broker rollover/New York-close Forex sessions.
- The research simulator uses tick-derived bars, not every raw tick for fill matching. No order book, partial fills, queue priority, latency, market impact, rejected orders or broker execution is modelled.
- Backtests support EMA trend and RSI reversion baselines only. They do not represent advanced ML/RL models.
- Backtests allow at most 365 calendar days and 10,000 bars per run; aggregation jobs allow at most 31 calendar days per invocation.
- Contract multipliers, lot steps, margin, conversion, financing/swap, taxes and broker-specific rules remain unmodelled.
- No MT5 live feed, depth capture, provider failover, FRED, GDELT, economic calendar, autonomous model training, live-paper feed or real execution is implemented.
- `LIVE_TRADING_ENABLED` remains hard-disabled.

## Verification boundary

The package includes offline tests, and the workflow is configured to execute them after a push or pull request. The current GitHub `main` commit had no Actions runs/status checks at the time Build 0.7.0 was prepared. The complete existing test suite and Vite build must run in GitHub Actions or on the user's machine after this overlay is applied. No network-provider, broker, performance or profitability validation is implied by offline tests.
