# Forex provider adapter plan — Build 0.5.0

The provider capability matrix is `forex-provider-matrix.json`. All entries are candidates or planned sources; none is connected by Build 0.5.0.

## Provider responsibilities

- Historical candidate: Dukascopy downloadable Forex bid/ask tick and candle history, subject to pair/date/interval availability and reuse terms.
- Live candidate: a broker-specific MetaTrader 5 terminal/feed. MT5 is an API/platform connection; the selected broker determines the quote stream and whether any market-book depth is exposed.
- Macro/news candidates: FRED time series and GDELT news discovery. No ingestion worker is connected yet.
- Twelve Data is optional and is not a required or primary dependency.

## Adapter requirements

Every adapter must declare supported pairs, data types, history range/resolution, live transports, book depth, rate limits, authentication model, licence/use restrictions, timezone semantics, sequence/watermark behaviour, reconnect/recovery support and cost. Capability claims must be verified against current provider documentation and an actual account/feed.

Keep raw source events immutable. Normalize without losing provider identity. A missing quantity or depth field stays null. Never merge OTC quotes/order books from different brokers and label the result as a global book. Do not mark a provider `CONNECTED` until a live integration test verifies timestamps, bid/ask, reconnect behaviour and data provenance.
