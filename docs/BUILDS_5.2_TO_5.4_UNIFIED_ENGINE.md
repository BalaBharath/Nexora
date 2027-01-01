# Nexora Builds 5.2.0–5.4.0 — Unified algorithm, replay and paper execution

## Release scope

This coordinated release establishes three connected contracts.

- **5.2.0 — Unified Algorithm Engine:** registered strategy definitions and a pure, deterministic MarketSnapshot-to-StrategyDecision evaluator. Every decision records the strategy/version, exact parameter hash, bar snapshot hash, decision cutoff, indicator explanation and cost assumptions.
- **5.3.0 — Point-in-Time Replay:** replay only over already archived, complete, provider-scoped local bid/ask tick bars. Signals use completed bars available by a simulated cutoff; point-in-time fact IDs are recorded; fills use a subsequent recorded quote whose timestamp and availability follow the decision cutoff.
- **5.4.0 — Unified Paper Execution:** common paper order, fill, position and append-only event ledgers for LIVE_PAPER and HISTORICAL_PAPER. Orders support idempotency, acceptance/rejection, partial fills, cancellation, protective levels, partial exits and closed positions.

## Existing-system integration

Nexora already had deterministic strategy functions, point-in-time bar/fact storage, tick-derived bid/ask archives, and a read-only MT5 quote bridge. This release adds a common contract and service endpoints over those foundations.

The existing Live-Paper API and dashboard now create, fill, close and read new Live-Paper positions through the Build 5.4 shared ledger. The API still includes read-only legacy records so positions opened before the update remain visible and closeable. Historical-Paper replay creates its paper orders and positions in the same new ledger, partitioned by replay/symbol/strategy portfolio key so separate strategy books do not merge.

The older historical-paper simulator and older simplified paper ledger are not silently migrated into the new engine. The new algorithm replay is the first historical workflow wired to the new shared ledger.

## API

### Algorithm engine

- GET /api/algorithm-engine/strategies
- POST /api/algorithm-engine/evaluate
- POST /api/algorithm-engine/replay
- GET /api/algorithm-engine/replays
- GET /api/algorithm-engine/replays/{run_id}

The currently registered baselines are ema_trend@1.0.0 and rsi_reversion@1.0.0. They are deterministic rule baselines, not trained AI agents, probabilities or profitability claims. WAIT is a first-class decision.

The evaluator requires timezone-aware decision timestamps and completed, valid bars. It rejects a bar closing after the decision cutoff or a bar not available at that cutoff. Every input bar must have valid positive OHLC data and a unique close timestamp. Strategy parameters are range-checked and unknown parameter names are rejected. Evaluation is pure and does not place orders.

### Point-in-time replay

Replay accepts a symbol/timeframe set and a date range of at most 365 days per request, matching the existing local tick-bar archive reader's bounded range. It never downloads history. Each requested symbol must already have at least 60 complete local bid/ask bars from the selected provider; all selected archives are validated before execution begins.

The signal is calculated from midpoint OHLC derived from the stored bid/ask bars. A replay decision stores a SHA-256 snapshot identity and the IDs of point-in-time facts available under the selected fact-availability policy. The baseline strategies do not yet consume news as a directional input; recording the facts makes context auditable without pretending a news model is active.

The replay waits for a recorded quote after bar-close plus the configured source delay. Because the current archive reader exposes quote bars rather than an arbitrary tick-at-time query, this release uses the next complete bar's last recorded bid/ask quote as the simulated fill quote. It does not use a quote that predates the decision cutoff.

For protective OHLC exits, if both stop and target are touched in a bar, stop-loss takes priority. OHLC cannot identify the exact trigger tick, so detection is bar-level and the simulated exit uses the bar's last recorded bid/ask quote. It is not a guaranteed stop price. Positions open at the end of the selected window are reported and not forcibly closed using a past quote.

### Unified paper execution

- GET /api/paper-engine/state
- POST /api/paper-engine/orders
- POST /api/paper-engine/orders/{order_id}/fills
- POST /api/paper-engine/orders/{order_id}/cancel
- POST /api/paper-engine/positions/{position_id}/protect
- POST /api/paper-engine/positions/{position_id}/close

The existing Live-Paper compatibility routes are also unified:

- POST /api/live-market/paper/orders
- POST /api/live-market/paper/positions/{position_id}/close
- GET /api/live-market/paper/state

LIVE_PAPER only accepts quotes from the existing connected, fresh MT5 read-only feed and uses the existing portfolio-risk governor for entries. The original provider and broker are pinned to the paper position. Caller-supplied live quotes are rejected. Live-Paper entry requests from the existing dashboard go through the shared ledger. New unified Live-Paper positions are counted by the existing portfolio concentration gate. Existing pre-5.4 positions remain visible and closeable through the legacy compatibility path.

HISTORICAL_PAPER requires a quote object containing bid, ask, event time, availability time, provider ID and source name. A quote unavailable at or after the decision cutoff is rejected. Historical orders and fills retain source provenance.

The ledger records SUBMITTED followed by ACCEPTED or REJECTED, PARTIALLY_FILLED, FILLED, CANCELLED, PROTECTED, PARTIALLY_CLOSED and CLOSED events where applicable. Fill and event tables are append-only. Reusing an idempotency key with different order parameters is rejected.

## Safety and limitations

- No historical data is downloaded by this release or by the apply/test process.
- No provider API is called by the strategy evaluator.
- No broker order endpoint is used or created.
- LIVE_REAL is rejected by the new paper API; the existing LIVE_TRADING_ENABLED hard lock remains in place.
- Existing local archives and .data contents are not migrated or overwritten.
- Paper fills are simulations. Queue priority, market impact, execution latency, financing, broker-side rejection, exact stop-trigger ticks and guaranteed fills are not modelled.
- Fixture tests establish deterministic software behavior only. They do not establish strategy profitability or readiness to freeze parameters.
- The existing five-year 2+3 policy remains unchanged. Use bounded yearly/365-day slices for replay after required historical data and provider terms have been separately verified.

## Local validation

From D:\Project - S after pulling main, run:

    .\.venv\Scripts\python.exe -m pytest tests\test_unified_algorithm.py tests\test_unified_paper_engine.py tests\test_algorithm_engine_api.py tests\test_algorithm_replay.py tests\test_live_paper_unified_integration.py -q
    .\scripts\run-tests.ps1

The full script runs the backend test suite and dashboard production build.
