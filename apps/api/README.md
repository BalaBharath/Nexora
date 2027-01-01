# Nexora API

Run from the project root with `python -m uvicorn apps.api.app.main:app --reload --port 8000`. Interactive API schema: `http://127.0.0.1:8000/docs`. The local SQLite archive and raw/Parquet research archives are stored under `.data/` by default. The API accepts only the seven configured Forex major pairs.

Build 0.8.0 adds append-only point-in-time fact/bar archives and chronological replay through the shared research orchestrator. The API exposes strict public-information, Nexora-observed and source-timestamp reconstruction policies. It does not retroactively assign availability to legacy bars/events, connect to a live provider or place broker orders.

Build 0.9.0 exposes GDELT recent-news sync, FRED/ALFRED vintage-aware macro imports, timestamped economic-calendar CSV ingestion and a context-only news/macro replay agent. Provider requests occur only after explicit API/UI actions.

NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE

Build 1.0.0 adds optional read-only MT5 quote snapshot endpoints under `/api/live-market`. The MetaTrader5 Python wheel is an optional Windows-only dependency in `requirements-mt5.txt`; it is not required for offline tests.

NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION

Build 1.0.1 supports `NEXORA_MT5_SERVER_UTC_OFFSET_HOURS`. Raw MT5 tick timestamps are preserved as `source_event_ts_ms`; `event_ts_ms` and `event_time` are corrected UTC values used for quote freshness. SQLite migration is additive.

NEXORA_BUILD_1_1_0_TO_1_3_0_LIVE_RESEARCH_STACK

Builds 1.1.0–1.3.0 add manually controlled MT5 tick-history polling, completed
quote-derived bars, and explicit-parameter paper-only fills. Routes are under
`/api/live-market`. No broker order route or live execution capability exists.

NEXORA_BUILDS_1_4_TO_1_8_LIVE_INTELLIGENCE_STACK

Builds 1.4.0–1.8.0 add `GET /api/live-market/paper/readiness` and `GET /api/live-market/intelligence/snapshot`. The latter uses only completed bars recorded from the active MT5 quote source. Paper entries/exits are restricted to the currently connected provider/broker identity. Feature, regime and strategy endpoints are read-only; strategy candidates do not submit paper orders. Real broker execution remains hard-disabled.

<!-- NEXORA_BUILDS_1_9_TO_2_2 -->
## Builds 1.9.0–2.2.0 API additions

- `GET /api/data-ops/summary`: local disk categories, historical tick coverage, PIT facts and bars; no network calls.
- `GET /api/data-ops/plan`: a bounded, sample-based Dukascopy date/pair acquisition estimate; dry-run only.
- `POST /api/data-ops/import-pit-bars`: imports existing local tick-derived mid bars to the immutable PIT store; no provider download.
- `POST /api/research-validation/cost-sensitivity`: replays the same provider-scoped tick-derived bid/ask bars at 1x/2x/3x commission and slippage assumptions.
- `POST /api/research-validation/walk-forward` and `GET /api/research-validation/walk-forward`: expanding chronological train/validation/OOS diagnostics, persisted in `research_experiments`.

The walk-forward runner does not fit or optimize parameters. Real execution remains disabled.

## Builds 2.3.0–2.4.0 risk endpoints

- `GET /api/risk/portfolio`: open live-paper positions and active concentration policy.
- `POST /api/risk/paper-preflight`: evaluate a proposed live-paper entry against the same policy without placing an order.

The actual live-paper entry route enforces the concentration policy in its SQLite transaction. Rejected entries create no order or fill. Historical-paper and real broker execution are not affected.
NEXORA_BUILDS_2_3_TO_2_4

## Build 2.5.0 position sizing

- `POST /api/risk/size`: calculates a proposed live-paper base-unit quantity from manually entered USD equity, risk percentage, stop reference and fresh active-broker quotes.
- Uses USD identity conversion for USD-quoted pairs and the active broker's fresh USDJPY/USDCAD/USDCHF mid quote for JPY/CAD/CHF quote currencies.
- No order is placed. The stop reference is not persisted or monitored. Existing paper-entry limits are rechecked by the order route.

NEXORA_BUILD_2_5_0_LIVE_PAPER_RISK_SIZING

## Builds 2.6.0–2.8.0 risk APIs

- `GET /api/risk/protection`: active protection levels for open live-paper positions.
- `POST /api/risk/protection/set`: validate and attach a stop-loss and/or take-profit level.
- `POST /api/risk/protection/check`: user-triggered quote check; closes a simulated position if a level was crossed.
- `GET /api/risk/circuit-breaker` and `POST /api/risk/circuit-breaker/configure`: inspect/configure daily realized-loss and realized drawdown limits.
- `GET /api/risk/currency-exposure`: fresh-quote, multi-currency live-paper exposure snapshot.

All operations are paper-only. Stop/target checks do not run in the background. Circuit breakers use close-time USD-converted realized P&L and fail closed on unconverted closes. Exposure totals are withheld when required quotes are missing or stale.

NEXORA_BUILDS_2_6_TO_2_8

## Builds 2.9.0–3.1.0 protection operations

- `POST /api/risk/protection/check-all`: one user-triggered sweep of every open position with ACTIVE protection.
- `GET /api/risk/protection/monitor`: process-local monitor status and counters.
- `POST /api/risk/protection/monitor/start`: explicitly arm the monitor with a 1–60 second interval and explicit simulated exit-cost assumptions.
- `POST /api/risk/protection/monitor/stop`: stop the worker.

The monitor is off by default, stops on MT5 disconnect or API shutdown, and does not survive a backend restart. It uses the latest recorded quote and the existing simulated close path only.
NEXORA_BUILDS_2_9_TO_3_1

## Builds 3.2.0–3.4.0 risk tooling

- `GET /api/risk/reliability`: read-only status of latest active-broker recorded quotes across the configured pairs.
- `POST /api/risk/reliability/audit`: append an immutable local quote-quality audit.
- `GET /api/risk/reliability/history`: read recent audit snapshots.
- `POST /api/risk/contract-margin/calculate`: offline margin estimate from explicit contract, lot, leverage, price, conversion and equity assumptions.
- Historical Paper accepts optional `risk_controls_enabled`, `stop_loss_pct`, `take_profit_pct`, `risk_per_trade_pct`, `daily_loss_limit_pct` and `max_drawdown_limit_pct` fields.

Reliability inspection never connects to MT5 or starts/stops the recorder. The monitor independently pauses fail-closed after any failed sweep/worker error and requires manual review/rearm. The margin calculator does not fetch broker specifications or account equity. Historical mode remains OHLC-only and reports abstract simulation-capital units, not broker currency or quote-currency P&L. No paid service, cloud dependency, network market download or real order route is added.

## Build 3.5.0 dashboard data paths

The Trading Cockpit is a frontend-only composition over existing read endpoints:
- `GET /api/market/bars` for local archived OHLC bars in Historical Paper and archive-reference mode.
- `GET /api/live-market/status` and `GET /api/live-market/bars` for currently connected broker-scoped Live-Paper quotes and completed bars.
- `POST /api/live-market/bars/build` only after the operator presses **Build bars from recorded ticks**; it reads locally recorded ticks and writes completed/revised bars.
- `GET /api/live-market/intelligence/snapshot` for read-only research candidates.
- `GET /api/live-market/paper/state` for read-only simulated positions, orders and fills.
- `GET /api/historical-paper/runs` for saved historical simulation summaries.

No new API route is added. The dashboard does not send paper orders, close positions, access MT5 account information or create real broker orders.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT

## Build 3.6.0 dashboard reads

The seven-pair monitor reuses `GET /api/live-market/status`, `GET /api/live-market/intelligence/snapshot?timeframe=1m`, source-scoped `GET /api/live-market/bars`, `GET /api/live-market/paper/state` and `GET /api/risk/protection`. Historical and locked reference views reuse `GET /api/market/bars`. Bar building remains an explicit user action through the existing `POST /api/live-market/bars/build` route for 1m, 5m, 15m and 1h.

No backend route, database migration or package is added in this release. The dashboard's polling is bounded to the selected local workstation and uses the existing local API. It does not place or modify orders.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION

## Build 3.7.0 opportunity journal API

- `POST /api/live-market/opportunity-journal/capture`: explicitly compute the current live 1m research snapshot and append any new candidate/data-state lifecycle events. This endpoint does not submit paper orders.
- `GET /api/live-market/opportunity-journal/events?limit=50`: read recent append-only journal events; optional `symbol` filter.
- `GET /api/live-market/opportunity-journal/status`: report event count, last event time and capture policy.

The dashboard calls capture only while the operator has enabled the journal on the Trading Cockpit. Its 15-second cadence is browser-driven, not a backend worker; closing the page stops capture. A connected current MT5 provider/broker is required to persist live observations. Disconnected snapshots are returned as not-recorded and do not invalidate existing candidates.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL

## Combined Builds 3.8.0–4.3.0 automation APIs

- `GET /api/automation/council/snapshot`: explainable deterministic specialist votes and risk-review candidates.
- `GET/POST /api/automation/control`: read/update persistent global paper automation controls (OFF by default).
- `POST /api/automation/worker/start` and `/stop`: separately arm/stop the process-local Live-Paper new-entry worker.
- `GET /api/automation/events`, `/attempts`, `/recovery/check`: audit, idempotent attempt history and read-only consistency checks.
- `GET /api/automation/historical-coverage`: read-only per-pair/timeframe/date-range count and readiness for existing local bars.
- `POST /api/automation/historical-replays`, `GET /api/automation/historical-replays`: saved per-trade historical replay from local OHLC archives.
- `POST /api/automation/forward-assessment`, `GET /api/automation/forward-assessment/latest`: paper-forward evidence reports.

The worker uses existing simulated paper endpoints, active-broker fresh quote sizing, the existing portfolio/risk/circuit-breaker gates and the local protection ledger. It does not submit broker orders or read an account. No historical provider download is performed.
