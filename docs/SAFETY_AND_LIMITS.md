# Safety, scope and limitations — Combined Builds 3.8.0–4.3.0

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

<!-- NEXORA_BUILDS_1_9_TO_2_2 -->
## Builds 1.9.0–2.2.0 safety and limits

- Data operations and dry-run planning make zero network requests. Dukascopy S3 remains Requester Pays and requires the existing explicit local configuration flags plus command-line acknowledgements.
- Storage forecasts are calculated from observed completed local archive samples. Missing-pair daily rates are reported as unavailable rather than invented. Weekday estimates do not account for FX holidays or missing provider objects and do not estimate AWS charges.
- Batch PIT import reads existing local tick-derived bars only, is limited to 31 calendar days and no more than 10,000 possible bars per pair, and writes mid-price bars with reconstructed availability timing. This does not certify exact historical public availability.
- Cost sensitivity uses bid/ask quote sides for spread plus deterministic adverse slippage; commission is an additional assumed cost. It does not model order-book depth, partial fills, latency distributions, liquidity impact or broker financing.
- Walk-forward windows are chronological and independent from flat. Fixed baseline rules are evaluated; no parameter fitting or selection occurs. Results are diagnostics, not evidence of predictive edge or future profitability.
- Real execution remains hard-disabled. No broker order route is added.

## Builds 2.3.0–2.4.0 portfolio-risk limits

- The governor is a conservative concentration guard only: five concurrent live-paper positions and one open position per pair.
- It checks the current SQLite live-paper ledger inside the same transaction used to create a new simulated order.
- Idempotent replays of an existing order are returned before new-entry risk evaluation and do not create another position.
- It does not compare unlike currency notionals, calculate account-currency exposure, size by stop distance, calculate margin/leverage, impose daily-loss/drawdown limits, or govern historical-paper runs.
- No autonomous strategy order submission or broker order route is added. Real execution remains hard-disabled.
NEXORA_BUILDS_2_3_TO_2_4

## Build 2.5.0 — position-size calculator boundary

- The calculator is proposal-only. It does not create an order, position or fill.
- Account equity is manually entered in USD; Nexora does not query MT5 account information.
- Risk percentage is hard-capped at 2.0% per calculation. This is a software guardrail, not a recommended risk level.
- Currency conversion uses fresh USD cross quotes from the currently connected MT5 provider/broker; stale, invalid, missing or disconnected quotes fail closed.
- The stop price is only an input to the size calculation. It is not attached to the position, monitored, or auto-executed.
- Estimated stop loss excludes slippage, commission, gaps, financing and execution uncertainty. Whole base units are not broker lots; contract size and minimum/step rules are not checked.
- The existing concentration guard is rechecked by actual paper entry. A successful size calculation is not an execution approval.
- Daily loss, drawdown, multi-currency exposure, margin/leverage, historical-paper risk, automatic paper exits and real execution remain unimplemented. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_2_5_0_LIVE_PAPER_RISK_SIZING

## Builds 2.6.0–2.8.0 safety boundaries

- Build 2.6 protection is persisted in a separate additive table. The dashboard requires an explicit user action to check levels. It checks LONG positions against bid and SHORT positions against ask, then uses the existing fresh-quote paper close with adverse slippage and commission inputs. It is not a continuously running stop monitor and cannot guarantee a fill at the level.
- Build 2.7 circuit breakers use realized net P&L converted into USD using a fresh active-broker conversion quote at close time. Unrealized P&L, margin, financing and open-trade risk are excluded. If a conversion is unavailable, the close is still allowed and recorded as unconverted; new entries are then blocked until the operator reviews the record and explicitly resets the baseline.
- Changing an existing circuit-breaker policy requires explicit baseline-reset acknowledgement. Resetting starts a new realized-equity measurement window; earlier close records are retained but excluded from the new baseline.
- Build 2.8 exposure is a current notional currency-balance report, not VaR, margin usage, liquidation value or a loss forecast. It requires fresh quotes from one active broker source; partial totals are not presented as complete.
- No external market download, credential access, broker account read or real order submission is introduced. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILDS_2_6_TO_2_8

## Builds 2.9.0–3.1.0 — protective monitor safety

- Batch checks include only open positions with an ACTIVE protection record. Each position result is isolated; a stale/missing quote for one position does not hide the results for other positions.
- The monitor is process-local and OFF by default. It can run only after an explicit start request, a connected MT5 source and at least one ACTIVE protective level attached to the connected broker.
- Poll interval is bounded to 1–60 seconds. Slippage and commission are explicit operator inputs; zero is allowed only when the operator explicitly supplies zero.
- Each sweep uses the existing quote-side protection checker and paper close path. LONG protection evaluates bid; SHORT protection evaluates ask. The close path re-reads a fresh quote and applies the stated adverse slippage/commission assumptions.
- Stale quotes, disconnected feeds, recorder gaps, polling gaps and price gaps can delay or worsen simulated exits. This monitor is not a broker-side protective order and cannot guarantee a trigger or fill at the configured level.
- Only one monitor worker runs in an API process. Manual batch sweeps serialize with monitor sweeps. The worker stops when no ACTIVE protections remain, on MT5 disconnect and API shutdown; it is not automatically restored after restart. Multiple API worker processes are not coordinated and are outside the supported local-single-process setup.
- No broker order endpoint, account credential read, market download or real execution is added. `LIVE_TRADING_ENABLED` remains hard-disabled.
NEXORA_BUILDS_2_9_TO_3_1

## Builds 3.2.0–3.4.0 safety boundaries

- Quote reliability uses the latest locally recorded `live_ticks` row from the active provider/broker. It is observational only; it does not connect MT5, start/stop the tick recorder or guarantee feed continuity. The monitor separately pauses fail-closed after a failed protective sweep or unexpected worker exception; operator review and manual rearm are required. Audits are append-only SQLite records.
- Contract/margin estimates use operator-supplied contract size, minimum/step volume, leverage, price, quote-to-USD conversion and equity. These assumptions must be copied from the selected broker's instrument specification and verified by the operator. No MT5 account information or broker contract metadata is read. A passed estimate is not an order approval.
- Historical risk controls are opt-in. Entry notional is the smaller of risk budget divided by stop distance and the existing per-entry capital-allocation cap. OHLC checks use stop-first conservative handling when stop and target are both touched within one candle; gaps and intrabar sequencing cannot be reconstructed from OHLC.
- Historical runs keep equal subaccounts per selected pair. P&L uses abstract simulation-capital units only. Contract size, pip value, broker account currency and quote-currency conversion are not modeled; do not interpret results as broker-account P&L.
- Daily loss and drawdown stops use realized simulation P&L only and block later entries; they do not forcibly liquidate an open position. One open position per selected symbol is simulated; there is no portfolio-wide cross-pair concurrency or exposure governor in this historical layer.
- No paid API, hosted service, GPU or external data download is introduced. `LIVE_TRADING_ENABLED` remains hard-disabled.

## Build 3.5.0 cockpit boundaries

- Trading Cockpit is read-only. It adds no order-entry, order-close or order-edit action.
- Live-Paper bars are filtered by the current connected MT5 provider ID and broker label. When disconnected, the cockpit clears live bars and does not label old snapshots as current.
- The explicit bar-build button processes only locally recorded ticks. It does not connect MT5, start the recorder or download data.
- Historical Paper/Live-Real reference candles use the existing local OHLC archive. Live-Real is locked; those candles are not a real-time feed.
- EMA/RSI values and candidate labels are research context, not calibrated probabilities or recommendations. The chart's EMA overlays are visual only.
- The order/position/fill ledger is observational and scoped to the selected pair and active broker source. P&L remains in the existing simulator currency semantics.
- No third-party charting dependency, cloud service, paid API, account read or broker order route is added. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT

## Build 3.6.0 workstation boundaries

- Candidate strength is scaled from the existing deterministic research rule output. It is not a calibrated probability, expected return or evidence of profitability.
- The current leader is held unless it is no longer represented by a candidate or a challenger exceeds it by at least 0.08 on the 0–1 rule-strength scale.
- Live charts, quote fields, positions and fills must match the currently connected MT5 provider and broker identity. Disconnected Live-Paper mode must not fall back to archive candles.
- Historical and Live-Real chart panes use local archive bars; Live-Real remains locked and these bars are not a live feed.
- The 30m pane is a display aggregation from six consecutive complete 5m bars. Missing intervals are withheld, not interpolated.
- SL/TP overlays display previously stored live-paper protection records. They are not broker-side stops and are not monitored by this UI. Existing monitor behavior and its limitations continue to apply.
- Forex bid/ask and any depth are source-specific OTC broker information. Do not describe it as a consolidated global order book or global traded volume.
- The screen is read-only. It does not create, modify, close or route paper/real orders, start the recorder automatically, or run autonomous agents.
- No historical per-trade replay, persistent candidate alert store, calibrated win probability, WebSocket stream or portfolio equity curve is introduced.
- `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION

## Build 3.7.0 journal boundaries

- Journal capture is explicit and browser-driven at a 15-second cadence only while enabled on the open Trading Cockpit. Closing the page or pausing capture stops new observations.
- Candidate detection and invalidation are observations from existing deterministic research rules, not trade approvals, probabilities or orders.
- A candidate is marked no-longer-qualified only when its pair has a READY current snapshot. Stale/disconnected/warming-up data cannot falsely invalidate it.
- The journal is a local append-only SQLite event history. It is not a push-notification service, guaranteed alerting system, multi-process scheduler or lossless market-data recorder.
- No paper order is created, modified or closed. No broker account data is read. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL

## Combined Builds 3.8.0–4.3.0 boundaries

- Specialist council rules are deterministic and explainable. A council result is only qualified for the separate portfolio risk review; it is not a probability or an order.
- New automated paper entries are disabled by default, never auto-start after API restart, and require an explicit enable + arm action. Disabling the global policy signals the worker to stop; stopping new entries leaves the protection monitor running. The worker remains bound to the exact broker/provider source used when it was armed.
- Automated entries use the existing simulated paper ledger only, the exact MT5 broker/provider source active at arm time, current quote-side risk sizing, existing portfolio/circuit-breaker gates and local simulated protection records. A source switch/disconnect fail-closes the new-entry worker.
- The existing protection monitor is polling/process-local, not broker-side protection or a guaranteed fill. It is separate from the new-entry worker; re-arming the paper worker after API restart re-arms protection for compatible existing protected positions, but does not auto-start on application launch.
- The new-entry worker and monitor are not coordinated across multiple API processes. Use one local API process.
- Historical replay consumes the existing local OHLC archive only. The coverage endpoint checks available valid bars and reports whether at least 60 exist for each requested pair/range. It does not fetch new data. Entries use next-bar open; OHLC exits assume stop-first when both levels touch. P&L is per-pair quote-currency units, not aggregated USD.
- Paper-forward metrics use equal-weight normalized per-trade returns. They are not a broker account equity curve or real-trading readiness certificate.
- Reconciliation is read-only and does not auto-repair orders/positions.
- No credential/account read, real broker order endpoint, paid API, cloud service or automatic market-data download is introduced. `LIVE_TRADING_ENABLED` remains hard-disabled.
