# Build 0.5.0 — Forex-only implementation status

## Implemented in this release

- Active instrument registry narrowed to seven Forex major pairs.
- Gold removed from active registry, synthetic fixture generation, Data Hub selectors and automated test expectations.
- Existing non-Forex rows are retained in SQLite and hidden from public market-bar access, active coverage and Data Hub catalogue/import-history views. A low-level archive reader remains available for auditing or closing pre-existing paper positions; new backtests and paper entries reject deferred assets.
- Scan defaults and agent catalogue are Forex-specific.
- Forex currency-strength and pair-correlation endpoints are published under `/api/forex/*`; the former cross-market paths remain hidden compatibility aliases.
- Dashboard language and market-monitor controls describe Forex pairs only.
- Provider capability/selection plan and OTC market-data identity rules are documented.

## Existing capabilities retained

- FastAPI API, SQLite local archive, React/Vite dashboard, CSV OHLC imports and data-quality reports.
- Currency strength proxy and rolling correlations across configured Forex pairs.
- EMA/RSI baseline candidate generation, risk gating, opportunity records and agent traces.
- Historical-paper replay over locally archived OHLC bars.
- Synthetic data generator for seven Forex pairs; synthetic data remains a software fixture only.

## Partial / prototype only

- Historical strategies remain EMA crossover and RSI-threshold baselines, not a complete autonomous strategy ensemble.
- Historical replay uses OHLC bar assumptions, not historical bid/ask ticks, broker-specific depth, queue position, latency or partial fills.
- Current market-quality diagnostics use a simplified calendar approximation; a broker-specific Forex session calendar and holiday/DST handling are not implemented.
- Currency strength and pair correlations are simple statistical summaries, not regime-aware, cost-adjusted predictive models.
- Agent hierarchy is partly executable and partly a catalogue of future work.

## Not connected / not implemented

- Dukascopy historical download automation.
- MT5 terminal or broker live quote adapter.
- Bid/ask tick ingestion, historical tick normalisation and durable quote archive.
- Broker-provided market-book capture and reconstruction.
- Provider health, redundancy, failover and historical gap-fill.
- FRED macro or GDELT news ingestion.
- Broker authentication, live order routing or live position reconciliation.
- Production-grade risk and currency exposure allocation.

A provider listed in the matrix is a planned candidate, not an integration. Live-paper stays unavailable until a feed is connected and validated. Live-real remains disabled.
