# Nexora Forex architecture — Build 0.5.0

## Runtime shape

The current runtime is a modular monolith: one FastAPI process, SQLite in WAL mode, local files under `.data/`, and a separately served React dashboard. This keeps the current deployment light and avoids an unnecessary distributed system on the user's 8 GB machine.

## Active instrument universe

Seven Forex major pairs are registered: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD. Other asset classes are deferred. Existing legacy data remains in SQLite but is excluded from current registries, coverage and Data Hub datasets.

## Data path

`Provider adapter → Forex Data Gateway → source validation → timestamp/sequence normalisation → immutable raw archive → quote/tick and OHLC stores → features → Forex intelligence → strategy candidates → cost/eligibility gates → risk governor → paper execution`.

Every quote/trade/depth event must retain provider, broker/venue, instrument mapping, source event timestamp, local receive timestamp, sequence/update identifier when supplied, data type and raw-payload provenance. Bid, ask and book quantities are optional and must not be synthesized.

## OTC market-source identity

Spot Forex has no single consolidated global order book. Quotes, spreads, available liquidity and market-book depth belong to a broker or liquidity source. Never merge unrelated broker quantities into a synthetic global depth value. Cross-provider comparison is a reconciliation operation, not a summation operation.

## Historical and live archive

Raw inputs are immutable. Derived bars and features must retain source lineage and transformation version. A live stream collector must persist watermarks/checkpoints, detect sequence/time gaps, reconnect and backfill when the source supports it. Missing ticks or historical depth that were never captured must remain marked as unavailable.

The current code only supports validated OHLC CSV imports and OHLC-based replay. It does not yet connect the provider adapters or store tick/order-book events.

## Research and execution boundary

The research laboratory records metadata and remains separate from execution. `LIVE_TRADING_ENABLED` stays hard-disabled. A paper result or agent-catalogue entry is not proof of a live integration or profitability.
