# Nexora Forex architecture — Build 0.6.0

## Runtime shape

The runtime remains a lightweight modular monolith: one FastAPI process, SQLite in WAL mode, local files under `.data/`, and a separately served React dashboard. Large tick datasets are not stored as individual SQLite rows. SQLite stores day manifests and provenance; compressed Parquet stores normalized tick records.

## Active instrument universe

Seven Forex major pairs are registered: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD. Other asset classes are deferred. Legacy records remain in SQLite but are excluded from active registry and Data Hub views.

## Historical data path

`Dukascopy S3 (optional) → raw BI5 archive → streaming LZMA decoder → quote validation → day-partitioned Parquet → SQLite day manifest → Data Hub coverage`.

The provider transport is behind a dedicated adapter. Replacing Dukascopy later should require a new adapter that writes the same normalized schema, not changes to the strategy layer. Raw compressed inputs are immutable. Parquet files are derived and can be rebuilt from retained raw data.

## Resource controls

A single pair/date invocation is limited to 31 calendar days; the CLI defaults to a three-day cap unless explicitly raised. The S3 client uses adaptive retries, bounded connection pools and atomic `.part` writes. Decompression and Arrow output are processed in bounded batches. Do not load years of ticks into RAM on the user's 8 GB machine. Use a small sample date range first and check disk capacity.

## Quote identity and fields

Every Parquet record retains provider, normalized pair, session date, normalizer version, applied price divisor, event timestamp in UTC epoch milliseconds, bid, ask, ask/bid quote-volume fields, source record index and validation status. Dukascopy's documented quote-volume fields are preserved in millions of base currency units; they are not L2 market depth or consolidated traded volume. Source identity is never discarded.

## OTC market-source identity

Spot Forex has no single consolidated global order book. Quotes, spreads, available liquidity and market-book depth belong to a broker or liquidity source. Never merge unrelated broker quantities into a synthetic global depth value.

## Research and execution boundary

Build 0.6.0 does not feed tick data into the existing OHLC backtester. The current historical paper/backtest engine remains OHLC-based. Tick-aware backtesting, tick-derived bars and live MT5 feeds are separate future milestones. `LIVE_TRADING_ENABLED` remains hard-disabled.
