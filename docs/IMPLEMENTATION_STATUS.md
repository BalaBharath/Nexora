# Build 0.4.0 — implementation status

## Implemented in this release

- Single-page dashboard shell; no persistent sidebar.
- Top-left menu opens a modal navigation panel above a dimmed/blurred backdrop; page selection closes the panel and Escape closes it.
- Top execution-mode selector for Live · Real, Live · Paper and Historical · Paper.
- Live-real mode is explicitly locked; there is still no live order endpoint.
- Live-paper mode explains that a streaming feed is not configured and pauses automation rather than treating imported data as live.
- Historical-paper configuration with start/end dates, timeframe, markets that have stored bars for that timeframe, starting simulation capital, baseline strategy, execution-cost and slippage assumptions, and per-entry capital allocation.
- Backend historical-paper replay over stored OHLC bars, filtered by symbol/timeframe/date range.
- Multi-market simulation with equal sub-accounts; symbols with fewer than 60 bars in the selected range are skipped and reported. If no selected symbols meet the minimum, the request is rejected.
- Historical replay reads the previous completed bar for signals and uses the next bar open for simulated fills; any final open position is closed at the last available close.
- Costs and slippage are applied on simulated entry and exit. Aggregate profit, loss, costs, net P&L, ending balance and trade counts are persisted and returned.
- Historical-paper history returns aggregate summaries. The endpoint deliberately omits per-order/trade details.
- Intelligence navigation page displays the current agent hierarchy, honest status labels and recorded runtime traces in read-only form.
- Header Logout affordance is present; it truthfully reports that authentication is not implemented and performs no fake sign-out.

## Existing capabilities retained

- FastAPI backend, SQLite local archive, React/Vite dashboard.
- CSV OHLC import, Data Hub catalogue, provenance, diagnostics and conservative intraday resampling.
- Existing overview, market coverage, agent trace, decisions, opportunity, paper ledger, research metadata, news/event archive and system health views.

## Partial / prototype only

- Historical strategies are the existing EMA crossover and RSI threshold baselines. This is not yet the complete hierarchical agent execution system or an autonomous strategy ensemble.
- Equal sub-account allocation and per-entry fraction are simplified sizing assumptions, not a portfolio optimizer or exchange margin model.
- Historical fills use OHLC bar opens/closes, not bid/ask ticks, order-book depth, latency, partial fills, queue position or broker execution acknowledgements.
- Cost and slippage are configurable estimates. Contract multipliers, lot sizes, financing, taxes/fees, currency conversion and venue calendars are not yet integrated.
- The historical simulator does not download data and cannot replay beyond the locally archived date range.
- The existing agent catalogue is partly implemented and partly prototype/future. The Intelligence page is an observer, not an agent control console.
- Live-paper UI is present, but a live market-data adapter and always-on collector are not present.

## Not implemented / deliberately disabled

- Real-time MT5, Indian broker or exchange data adapters.
- Licensed market-data integrations, provider-specific subscriptions and gap-fill/reconciliation.
- External news API/RSS collection and event verification.
- Real broker execution, authentication, secure account linking, live order routing or live position reconciliation.
- Production-grade risk controls, broker margin calculation and contract-aware position sizing.

A page, status label, agent catalogue entry or simulation result does not imply that an autonomous AI model or broker integration exists. Implementation status is based on executable code and tests, not names in the UI.
