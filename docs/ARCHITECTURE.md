# Nexora Forex architecture — Build 0.7.0

## Runtime

Single-user local modular monolith: FastAPI, SQLite in WAL mode, immutable raw inputs and partitioned Parquet archives under `.data/`, plus a React/Vite dashboard. Keep the runtime data directory and local `.env` outside release overlays and source control.

## Active universe

EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD only. Legacy non-Forex records remain available for audit but are excluded from active instrument views.

## Historical tick pipeline

`Authorized provider → immutable raw daily tick file → versioned normalizer → quote validation → normalized Parquet → UTC tick-derived bid/ask/mid/spread bars → research API / backtesting`.

SQLite stores metadata and provenance, not individual high-frequency ticks. Raw BI5 is retained; normalized tick Parquet and derived bar Parquet are rebuildable artifacts. Source identity is retained throughout. Provider-specific data must never be blended into a synthetic global OTC Forex book or quote series without an explicit, defensible aggregation policy.

## Resource limits

BI5 decode and Parquet read/write are bounded. Tick-to-bar aggregation is limited to 31 calendar days per invocation. Historical tick-bar reads/backtests are limited to 365 calendar days and 10,000 bars per run. These bounds reduce memory and I/O spikes on the current 8 GB machine. Repeat aggregation over consecutive windows for longer archives.

## Quote and execution semantics

Bid, ask, mid and spread OHLC are computed from valid quotes only. Invalid source records remain auditable in the normalized tick archive and are not included in bars. Long simulation enters on ask and exits on bid; short simulation enters on bid and exits on ask. Adverse slippage and additional commission are applied. This is not a raw-tick fill simulator, broker emulator, order-book simulator or Level-2 reconstruction.

## Time semantics

All event timestamps and aggregation buckets are UTC. Daily bars use UTC calendar-day boundaries. They do not claim to represent any broker's daily close or New York rollover. Empty time buckets are not synthetically filled.

## Research and execution boundary

The current tick-derived simulator supports the existing EMA trend and RSI reversion baselines. It is not an advanced ML/RL model. Live MT5 market data, broker-specific depth, feed failover and real order execution are not implemented. `LIVE_TRADING_ENABLED` remains hard-disabled.
