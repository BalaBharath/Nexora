# Nexora product workspace specification

Status: agreed product direction; current implementation scope is identified separately.

## Product goal

Nexora is intended to become one integrated Forex monitoring, research and paper-trading workstation for seven configured major pairs: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD. It should not become a collection of disconnected dashboards. The same core workspace is used in Live-Paper and Historical-Paper; Live-Real remains visibly locked until a separate legal, broker, security, reconciliation and risk review is completed.

## Screen 1 — seven-pair opportunity monitor

Show all seven pairs together. Each pair card should display a completed 1-minute candle view, last available price, bid/ask and spread when a current broker quote is available, data freshness/quality, market regime and the strongest current research candidate. The top-ranked candidate should be brought to the first position and given a clear focus treatment; the other six pairs remain visible.

Ranking must use transparent, inspectable rule inputs. A displayed 0–100 value is a scaled rule-strength score unless/until it has been statistically calibrated. It must never be labelled as a win probability or expected return merely because it is displayed as a percentage. Avoid noisy reordering: preserve the current leader unless it ceases to qualify or a challenger exceeds it by a documented margin. A user's opened pair should remain selected while the overview continues updating.

A candidate is not an approved trade. Candidate detection, ranking, portfolio risk approval and order submission are separate stages. A strong candidate may still be rejected for stale data, spread, market conditions, exposure, concurrency limits, daily-loss limits or other risk controls.

Opportunity events that may disappear when a new candle arrives should eventually be persisted with the source, timestamp, pair, timeframe, feature snapshot, strategy version, score, reasons and expiry/invalidation conditions. Build 3.6.0 only displays the current read-only snapshot; it does not persist a durable alert history or send notifications.

## Screen 2 — selected-pair workstation

Clicking a pair opens one detailed workspace with three zones:

### Left — analysis and reasoning

Show the real data-validation state, source identity, quote/bar age, regime classification, timeframe context, strategy candidate(s), their reasons, disagreement/no-trade reasons, and portfolio/risk context. Each analysis item should be inspectable. Do not present static labels as autonomous agents that have actually executed. The current implementation distinguishes real outputs from future agent services.

### Center — five timeframe charts

Show the selected pair in 1m, 5m, 15m, 30m and 1h candlestick panes. Include clearly identified indicator overlays, entry/exit markers, open-position entry levels, and stop-loss/take-profit levels where the existing paper-protection record exists. A chart annotation must be traceable to its source ledger event. Missing bars must remain missing; never fabricate candles or interpolate a false continuous price path.

The 30m display may be derived from six consecutive complete 5m bars. If any constituent interval is absent, do not emit that 30m bar. The displayed timestamps must remain timezone-aware/UTC-grounded. Crosshair/time-window synchronization is a later interaction enhancement, not implied by simply showing the five panes together.

### Right — quote and execution context

Show broker-specific bid, ask, spread, quote timestamp and age; open paper positions; configured protection levels; orders; fills; and the event lifecycle. Distinguish local simulated records from broker-confirmed facts. The current MT5 connection is a broker-specific OTC quote source, not a consolidated global Forex feed.

Spot Forex has no single consolidated global order book. Show broker-provided depth only when the selected source genuinely supplies it, and label its provenance. Do not present tick volume as centralized traded volume or broker depth as global bid/ask volume.

## Data and processing architecture

1. Provider adapters ingest market quotes and external/historical facts with provider identity and event timestamps.
2. A normalization and quality layer validates symbols, timestamps, bid/ask relationships, staleness, gaps, duplicates and source changes.
3. A shared market-data layer builds completed timeframes once per source/pair, rather than making each chart or agent independently rebuild the same candles.
4. Feature, regime and strategy modules consume the same source-scoped completed-bar stream and produce versioned, explainable outputs.
5. The opportunity coordinator compares candidates across all seven pairs and preserves both accepted and rejected/no-trade explanations.
6. The portfolio risk governor evaluates any proposed trade independently of opportunity ranking.
7. The paper execution service records request, decision, order, fill, protection, close and P&L events as an auditable lifecycle.
8. The UI reads these shared outputs; it must not become the source of truth for trading logic.

The preferred future live-data distribution is one backend subscription/event pipeline shared by consumers. Build 3.6.0 still uses bounded local REST polling and existing routes; it does not add websocket streaming or autonomous execution.

## Risk and control requirements

- Global pause of new automated entries must be distinct from the state of already-open positions.
- An emergency stop must state whether it only blocks new entries or also requests simulated liquidation; it must not silently assume the latter.
- Open positions must retain their protection/monitoring policy when signal generation is paused, unless the operator explicitly changes that policy.
- Risk approval must account for pair and currency concentration, concurrent position limits, sizing, margin assumptions, spread/costs, quote freshness, daily realized loss and drawdown. A UI ranking score cannot override risk rejection.
- Every change to a risk limit, protection level, automation state or order must be auditable.
- Live-Real requires a separate future design/review. `LIVE_TRADING_ENABLED` remains hard-disabled in this project stage.

## Historical validation and evidence

A convincing strategy needs chronologically correct point-in-time data, bid/ask-aware fills, spread, commission, slippage, latency/quote gaps where measurable, event risk, walk-forward and out-of-sample testing, parameter sensitivity and paper-forward observation. Historical summaries must not be represented as live-ready evidence. Historical per-trade fill/decision records and replay controls are future requirements; existing aggregate run summaries are not a substitute for a trade ledger.

## What Build 3.6.0 implements

- Seven-pair 1m overview cards using the current active MT5 provider/broker, or clearly labelled local archive data in non-live modes.
- Candidate ordering based on existing deterministic `signal_strength`; 0–100 display is explicitly rule strength, not probability.
- An 8-point leader hysteresis threshold to reduce card reordering noise.
- Click-through three-zone pair workspace: analysis left, five candle panes in the center, quotes/ledger right.
- Live-paper chart data is filtered to the currently connected provider and broker.
- 1m, 5m, 15m and 1h panes use existing endpoints; 30m is derived only from six consecutive complete 5m bars.
- Existing open paper position entry, configured SL/TP and recorded paper fill markers are visualized when data falls within the chart's visible price/time range.
- Existing read-only quote, order and fill details are shown without adding an order action.
- Manual bar building processes the existing four supported live timeframes. It is never started automatically.

## Not implemented by Build 3.6.0

- Autonomous strategy execution or automatic paper-order placement.
- A real order path, account reads, broker credentials or broker-side stop orders.
- Persistent opportunity alerts, push notifications or a lossless tick stream.
- Real centralized Forex order-book volume or guaranteed market depth.
- Historical per-trade fills/replay, a portfolio equity curve or synchronized interactive crosshairs.
- Websocket streaming, a single server-side subscription bus or multi-process coordination.
- Statistically calibrated win probabilities or proof of strategy profitability.

These remain future engineering milestones and must not be described as delivered until implemented and tested.

NEXORA_PRODUCT_WORKSPACE_SPEC_V1

## Build 3.7.0 — opportunity lifecycle journal

The Trading Cockpit now has an operator-controlled live opportunity journal. While enabled in Live-Paper, the browser asks the backend to capture the current 1m seven-pair intelligence snapshot every 15 seconds. Candidate detection is persisted once per candidate/provider/broker. When a candidate disappears from a pair's current research output while that pair remains data-READY, a no-longer-qualified event is appended. Pair data-state changes (for example warming-up, stale, ready or live-feed-not-ready) are also recorded only when state transitions.

The event payload retains provider/broker identity, pair, timeframe, strategy, side, rank, rule strength, regime, completed-bar time, reasons and available feature/quote context. The event ledger is append-only and can be inspected after the candidate is no longer current.

This first journal is intentionally browser-driven, not a background service. Capture stops when the operator pauses it or closes the cockpit. A disconnected/stale feed does not invalidate previously detected candidates. No notification delivery, autonomous decision coordinator, paper-order submission or real execution is added. Future milestones may add durable service-side scheduling, alert delivery with acknowledgements, chart event navigation and historical per-trade replay, after separate design and reliability tests.

NEXORA_PRODUCT_SPEC_BUILD_3_7_0

## Combined Builds 3.8.0–4.3.0 implementation and evidence boundary

The Strategy Council is a set of deterministic specialist checks (data readiness, regime compatibility, EMA alignment, momentum and current broker spread). Missing live news/event integration is shown as ABSTAINED, never as a positive vote. Council outputs qualify for risk review only.

Global automation controls persist with `enabled=false` by default. Starting the one-process Live-Paper worker is a separate operator action. The worker checks the active provider/broker, council output, strength/spread limits, per-pair and portfolio position limits, daily automated-trade count, configured realized USD loss/drawdown circuit breaker, current USD-converted position sizing and the existing simulated entry service. It attaches local SL/TP protection and verifies the existing paper protection monitor assumptions; after an API restart, existing protected positions are re-armed only when the operator explicitly arms the worker and source/cost assumptions match. Disabling the global policy stops new entries. No order route exists outside Live-Paper simulation.

Historical replay reads only local OHLC rows already stored by Nexora. A read-only coverage endpoint reports valid bar counts/date ranges for each selected pair and timeframe, and the UI requires at least 60 valid bars per pair before replay. It records trade-level entries/exits and per-pair quote-currency equity/drawdown curves. The price basis may be midpoint/CSV/archive OHLC rather than executable bid/ask. It does not download Dukascopy or any other history.

Paper-forward validation uses closed simulated positions, return on each trade's entry notional, equal-weight normalized compounding and evidence gates. It does not combine unlike quote-currency P&L, and even a `PAPER_REVIEW_CANDIDATE` is only a human-review prompt. It is not permission for real execution.

Build 4.2 reconciliation reports local consistency issues but never modifies the ledger. Both paper automation and the existing protection monitor are process-local; deployments with more than one API process are unsupported until a shared worker/lease design is separately implemented.
