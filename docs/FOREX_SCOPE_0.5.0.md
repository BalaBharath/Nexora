# Nexora Build 0.5.0 — Forex-only scope

## Product boundary

Nexora is a single-user private quantitative research and autonomous trading platform. Build 0.5.0 narrows the active product to international Forex only. Its seven registered research pairs are EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF and NZD/USD.

Gold, Indian exchange instruments, cryptocurrencies, global equities, indices and all other commodities are deferred. This is an active-product boundary, not a deletion of historic archive data.

## OTC market-data model

Spot Forex is an over-the-counter market. A broker or liquidity source exposes its own quotes and any available market-book view. Nexora must retain the identity of each broker/provider, never sum quantities from unrelated books and never label a source-specific book as a consolidated global order book.

Historical bid/ask ticks, candles, and market-book updates are separate capabilities. Live book access does not imply historical book access. Nexora must archive live snapshots and incremental updates if future research requires reconstructable history; absent historical depth must remain unavailable rather than fabricated.

## Provider candidates

- Dukascopy: historical Forex bid/ask tick and candle data candidate; verify supported pairs, dates, granularity, download limits and reuse terms.
- MetaTrader 5 broker terminal: live quote/tick feed candidate; MT5 is the platform/API, while the selected broker supplies the feed and determines whether market-book depth is exposed.
- FRED: selected macroeconomic time-series candidate.
- GDELT: news/event discovery candidate; original publisher sources and rights remain relevant.
- Twelve Data: optional secondary quote source, not the required production backbone.

All provider states in the matrix are planned or not selected. Build 0.5.0 does not connect any provider.

## Current implementation boundary

The release narrows the active instrument registry, scan defaults, agent catalogue, Data Hub, market monitor, synthetic fixtures and tests. The existing CSV/OHLC archive, currency-strength calculation, pair correlations, historical-paper replay and agent trace infrastructure remain.

Still to implement: historical tick downloader/normalizer, live broker terminal adapter, bid/ask event store, order-book snapshot/delta reconstruction, session/DST calendar, provider health/failover, gap-fill, external macro/news ingestion and all real execution.

Live-real remains disabled. Live-paper remains unavailable until a genuine feed is connected and validated. The user's local `.data` and `.env` are preserved by the updater.
