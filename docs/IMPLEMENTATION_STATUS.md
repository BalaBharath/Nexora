# Build 0.1.0 — honest implementation status

## Working in this build

- Local FastAPI backend and React/Vite dashboard.
- Instrument registry for 7 Forex major research symbols plus XAUUSD reference.
- Timeframe groups and timeframe validation.
- SQLite local schema for bars, events, traces, candidates, decisions, paper ledger, backtests, research metadata, watermarks and checkpoints.
- CSV OHLC validation/import and bar coverage queries.
- EMA, RSI, ATR and basic trend summaries.
- EMA crossover and RSI threshold candidate generators.
- Expected-cost subtraction, net-edge minimum gate and deterministic risk veto.
- Multi-symbol scan with per-symbol observations and a decision trace, including no-trade outcome.
- Backtest for baselines with cost/slippage assumptions.
- Simplified paper fills/position records from saved eligible candidate.
- Event capture, de-duplication, observation archive and read-only replay endpoint.
- Simple currency strength and return-correlation summaries.
- Agent catalogue/status view, research hypothesis register and system storage telemetry.
- Synthetic demo dataset and automated backend tests.

## Partial / prototype only

- Gold-specific intelligence, Forex currency-strength, cross-market correlations.
- News/macro event memory (manual capture; not provider-fed or source-verified).
- Restart checkpoints/watermarks (metadata interfaces only; no provider gap-fill or stream reconciliation).
- Portfolio allocation (open position count cap only).
- Regime detection (EMA trend label only).
- Paper execution (instant simulated fill, not market microstructure).
- Backtest cost/fill assumptions (not sufficiently realistic for short-term strategies).

## Not implemented

- Real-time market data connectors or 24/7 collectors.
- Licensed, provider-verified FX/Gold history or live feed.
- Tick/order-book store, depth, quote/trade-flow agents.
- HMM, robust change-point, causal/invariant ML or probabilistic calibration.
- Currency strength model based on macro data; event-driven news NLP.
- Advanced specialist strategy pool, walk-forward/robustness suite, portfolio optimiser, CVaR, correlation-aware capital allocator.
- Full event-driven broker simulator, order book, partial fills and reconciliation.
- Independent autonomous child-agent runtime, LLM agent execution or model routing.
- Evolutionary strategy search, RL/meta-RL, market digital twin, adversarial agents, GPU job manager.
- Production authentication, deployment, alerting, SLA monitoring or any live order adapter.

A clean UI catalogue or a class named `Agent` does not mean a capable autonomous model exists. Status is shown per module to avoid confusion.
