# Safety, scope and limitations — Build 0.5.0

1. Active scope is the seven configured Forex major pairs only. Gold, Indian exchange instruments, crypto, global equities, indices and other commodities are deferred.
2. Spot Forex is OTC and fragmented. A broker's quotes or market-book view are source-specific, not a consolidated global order book. Preserve broker/provider identity and never sum unrelated book quantities.
3. This release has no live Forex provider adapter, no live broker order route and no live execution credentials. Historical paper is available; live paper waits for a verified stream; live-real remains disabled.
4. Dukascopy and MT5 are provider candidates only. Verify the exact historical coverage, feed fields, API/terminal requirements, licence and current broker terms before integration. MT5 is a platform interface; the broker supplies the market feed.
5. For an Indian resident, data access and demo research are distinct from permission to execute an overseas Forex product. Before any real order route, independently verify current RBI/FEMA rules, authorised persons/platforms, permitted products and broker eligibility. Do not assume offshore leveraged Forex/CFD trading is permitted.
6. EMA cross and RSI extremes are simple research baselines, not recommendations and not demonstrated profitable systems. Synthetic CSV files are software fixtures only.
7. OHLC backtests do not model bid/ask path, spread variation, queue priority, market impact, latency, partial fills, rejects, financing/swap or all broker fees. Cost assumptions must not be mistaken for actual provider prices.
8. Paper quantity/P&L are abstract simulator units until contract, lot, leverage, conversion and broker margin rules are implemented.
9. Research metadata is isolated. No RL, meta-RL, evolutionary strategy generation, neural model training, GPU worker or automated model promotion is present.
10. News/macro feeds and authoritative Forex calendars are not connected. Events currently require manual entry or are system observations.
11. API authentication is not enabled because the application is intended for loopback local use. Do not expose it publicly or to a LAN without authentication, authorisation, TLS, rate limits and operational controls.

NEXORA_BUILDS_1_4_TO_1_8_LIVE_INTELLIGENCE_STACK

## Live paper and research intelligence

New paper entry/exit fills require the active MT5 adapter and the same provider/broker source. The intelligence panel is read-only; its candidate signals are never routed into the paper simulator. MT5 polling is not guaranteed lossless. `LIVE_TRADING_ENABLED` remains false and no broker order API is called.
