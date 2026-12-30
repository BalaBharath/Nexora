# Safety, scope and limitations

1. This build is research and simulated-paper software. It has no live broker adapter, no live order route and no live execution credentials.
2. Forex and Gold symbols in the registry are research identifiers. They are not venue mappings or confirmation of trade eligibility. `XAUUSD` is a reference symbol; MCX Gold contracts and global OTC/CFD products are not interchangeable.
3. Before any future live capability, independently verify current RBI/FEMA/exchange/broker product eligibility, venue, contract details, data/API permissions, costs, leverage/margin and applicable rules for an Indian resident.
4. EMA cross and RSI extremes are simple baselines, not recommendations and not demonstrated profitable systems. The synthetic dataset is strictly a software fixture.
5. Backtesting assumes bar-close fills and approximates round-trip costs as two sides. It does not model bid/ask path, queue priority, market impact, latency, partial fills, order rejects, financing/swap, contract multipliers, tax or all fee schedules.
6. Paper orders are immediate abstract fills. Quantity and P&L are not converted into INR, lots, contract units or account-margin requirements.
7. Risk limits are prototype hard gates, not a complete portfolio risk framework. No production risk limits have been approved.
8. Research metadata is isolated. No RL, meta-RL, evolutionary strategy generation, neural model training, GPU worker or automated model promotion is present.
9. A fresh feed, news connector and authoritative economic calendar are not connected. Events currently require manual creation or are system observations.
10. API authentication is not enabled because this is configured for loopback local use. Do not expose it to a LAN or public internet without adding authentication, authorisation, TLS, rate limits and operational controls.
