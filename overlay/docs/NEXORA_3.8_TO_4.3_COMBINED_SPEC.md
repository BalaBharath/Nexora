# Nexora combined engineering release: Builds 3.8.0–4.3.0

Status: implementation package for local validation. The six milestones are separated in code and documentation but installed by one guarded overlay.

## Product direction

Nexora remains one integrated workstation for EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD. The seven-pair opportunity monitor and five-timeframe selected-pair workstation from Build 3.6, plus the persistent opportunity journal from Build 3.7, remain the product's market-facing surface. This combined update adds the decision, research, paper automation and evidence services behind that interface.

## Build 3.8.0 — deterministic strategy council

- Adds independent rule-based checks for data readiness, market regime, EMA alignment, short-term momentum and current broker spread.
- News/event context explicitly abstains because a live point-in-time news feed is not connected to this candidate pipeline.
- Council output includes each rule's PASS, DISAGREE, BLOCKED or ABSTAINED result and explanation.
- A council result can only be `QUALIFIED_FOR_RISK_REVIEW`; it is not an order approval or win probability.

These are deterministic specialist modules, not newly trained neural networks, LLM agents or evidence of model intelligence.

## Build 3.9.0 — global automation and portfolio policy

- Adds persistent, versioned automation settings with an OFF default.
- Includes minimum rule-strength, maximum spread, per-trade risk, max concurrent positions, daily auto-entry count, maximum base units, ATR stop, target multiple, polling cadence and execution-cost assumptions.
- The existing portfolio governor and realized USD daily-loss/drawdown circuit breaker remain authoritative and are rechecked by the existing paper-entry path.
- Starting the worker is a separate explicit action after controls are saved. The existing realized-loss/drawdown circuit breaker must already be configured and enabled.

## Build 4.0.0 — detailed historical trade replay

- Runs the existing baseline EMA-trend or RSI-reversion rules against bars already in the local OHLC archive.
- Signals are formed from a completed prior bar and entries are simulated at the next bar's open.
- Stores individual entries/exits, exit reason, stop/target, quantity, costs, quote-currency P&L and per-pair equity/drawdown curves.
- Stop-loss is assumed first if both stop and target are touched in one OHLC candle. Adverse slippage and commission are configurable.
- Per-pair P&L stays in each pair's quote currency; unlike currencies are not combined into a fictional account balance.

No historical downloads are started. Pairs/timeframes need sufficient local bars before replay can run. At least 60 valid bars are required for each selected pair and range. The Automation Center's read-only coverage check shows valid bar counts and available first/last timestamps before replay; it never starts a download.

## Build 4.1.0 — explicitly armed automated Live-Paper entries

- Adds one process-local worker that polls the existing live-intelligence snapshot.
- A candidate must pass the strategy council, rule-strength/spread thresholds, current-source checks, position/daily-count limits, current USD-converted risk sizing and the existing portfolio/circuit-breaker preflight.
- Quantity is capped by an operator setting. Stop-loss and take-profit are attached through the existing local paper-protection ledger.
- When automated protection is attached, the existing paper protection monitor is explicitly started as part of the operator-armed workflow.
- Candidate attempts use a unique source+candidate key to prevent duplicate simulated entries. The worker remains bound to the exact broker/provider identity active at arm time; a source change or disconnect fail-closes new entries.
- Stopping new-entry automation does not stop the protection monitor for existing protected positions.

The worker is OFF by default, is never restored on startup, and uses the existing simulated Live-Paper ledger only. It sends no broker order.

## Build 4.2.0 — fail-closed operations and recovery

- Adds a single-worker state/status surface, cycle counters, rejection counts, error details and append-only audit events.
- Unexpected errors pause new automated entries and switch the worker to `PAUSED_ERROR`; restart requires operator review/reset.
- Adds read-only consistency checks for automation attempt records, local paper positions and active local protection records.
- Reconciliation does not repair, close, modify or delete a position/order.
- Runtime coordination is process-local and supports one local API process only; multiple workers are not coordinated.

## Build 4.3.0 — paper-forward evidence report

- Builds a persistent report from closed positions in the simulated Live-Paper ledger.
- Reports closed-trade sample size, distinct active close days, win rate, normalized per-trade expectancy, profit factor, per-pair metrics and an equal-weight normalized index/drawdown.
- Default evidence gates require at least 30 closed trades and 10 active close days. Reports remain `INSUFFICIENT_EVIDENCE`, `NOT_READY_FOR_FURTHER_PROMOTION` or `PAPER_REVIEW_CANDIDATE`.
- A paper review candidate is not a profitable-strategy claim, real-trading readiness result or execution authorization.

Because Forex P&L is recorded in different quote currencies, the forward report uses normalized return on each trade's entry notional for an equal-weight diagnostic. It does not report one aggregate USD account-equity curve.

## Historical data requirements

Historical data is essential. Build 4.0 uses the existing `.data` SQLite OHLC archive and the tick-derived archives already present in Nexora. It does not fetch or assume new history. Before a replay, confirm that each selected pair has complete, timestamped bars for the requested period and timeframe. A CSV can be imported through the existing Data Hub. Any later Dukascopy/backfill acquisition remains a separate explicit decision involving coverage, terms, download limits and possible AWS Requester Pays charges.

The local synthetic demo dataset remains a software fixture only and must not be used as performance evidence.

## Security and execution boundaries

- `LIVE_TRADING_ENABLED` remains hard-disabled in code.
- No broker account balance, credentials or real order state is read.
- Live automation creates only simulated entries through the existing paper ledger and the connected MT5 quote source.
- The MT5 source is broker-specific OTC quote data, not a consolidated global Forex feed or order book.
- Automation does not start on application startup. It requires a separate explicit enable and arm sequence.
- The paper protection monitor is process-local and polling-based, not a broker-side guaranteed stop. It is stopped on application shutdown and is not automatically restored on startup; explicitly arming paper automation can re-arm it for compatible existing protected positions.
- Before any later real-execution work, current Indian legal/regulatory eligibility, permitted instruments, broker/venue authorization, data rights, credential security, reconciliation and operational controls require an independent review.

## Final validation expectation

The complete user-machine backend test suite and dashboard production build must pass after applying the ZIP. The UI is intentionally left for one comprehensive inspection after all six milestones are installed. No Git commit, push, branch or pull request is performed by the updater.
