# Build 0.3.0 — implementation status

## Working in this release

- Local FastAPI backend and React/Vite dashboard with responsive layout and inline SVG navigation icons.
- Eight research instruments (seven Forex major research symbols plus an XAUUSD reference label) and configured intraday/swing timeframes.
- SQLite archive for OHLC bars, events, runtime traces, opportunities, decisions, paper ledger, backtests, research metadata, watermarks and checkpoints.
- CSV OHLC validation/import, immutable raw upload archive, duplicate suppression and import-batch provenance.
- Dataset catalogue grouped by symbol/timeframe, with bar counts, source counts, date range and import metadata.
- Read-only quality diagnostics for invalid OHLC values, off-grid transitions and potential missing intervals.
- UTC weekday approximation that excludes complete Saturday/Sunday intervals from gap estimates; this is not a provider/session calendar.
- Conservative intraday resampling: complete UTC-aligned buckets only, source provenance preserved, derived rows labelled `DERIVED`, existing target data protected from mixing.
- EMA, RSI, ATR and basic trend summaries; EMA crossover and RSI-threshold research candidates.
- Cost estimate, net-edge gate, deterministic risk veto, multi-symbol scan and decision trace including no-trade outcomes.
- Baseline OHLC backtesting with cost/slippage assumptions and simplified paper position records.
- Event capture, de-duplication, observation archive and read-only replay endpoint.
- Agent module catalogue, research hypothesis register and system storage telemetry.
- Synthetic demo dataset and automated backend tests.

## Partial / prototype only

- Weekend/session adjustment in data-quality reports is approximate; market holidays, Sunday-open periods, broker sessions and DST are not modeled.
- Intraday resampling requires strict UTC alignment and complete buckets. Daily resampling is disabled.
- Gold-specific intelligence, currency strength and cross-market correlations remain prototypes.
- News/macro event memory is manual; no provider feed or source verification is connected.
- Watermarks/checkpoints are metadata only; no provider gap-fill or stream reconciliation.
- Portfolio allocation is a basic open-position cap, not a multi-factor optimizer.
- Regime detection is a basic EMA trend label.
- Paper execution uses simplified immediate bar-based fills, not order-book/microstructure simulation.
- Backtest costs/fills are not sufficiently realistic for short-term strategy validation.

## Not implemented

- Licensed, provider-verified FX/Gold historical data or real-time feed; no 24/7 provider collector.
- Tick/order-book storage, depth, quote/trade-flow agents or execution-grade market microstructure.
- Provider-aware calendar, DST/session model, automatic missing-data gap-fill or broker-feed reconciliation.
- HMM, robust change-point, causal/invariant ML or probabilistic calibration.
- Macro-driven currency strength and event-news NLP.
- Advanced specialist strategy pool, walk-forward/robustness suite, portfolio optimizer, CVaR and correlation-aware capital allocator.
- Full event-driven broker simulator, order book, partial fills and reconciliation.
- Autonomous child-agent runtime, LLM model routing, evolutionary strategy search, RL/meta-RL, market digital twin, adversarial agents or GPU job manager.
- Production authentication, deployment, alerts, SLA monitoring or any live order adapter.

A dashboard page, agent catalogue entry or service name does not imply a capable autonomous AI model exists. Implementation state is based on executed code and tests, not labels.
