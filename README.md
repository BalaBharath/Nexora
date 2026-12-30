# Nexora — Build 0.4.0

**Focus:** single-page control room and multi-market historical paper replay.  
**Safety:** live-real execution remains hard-disabled. Live-paper is shown as unavailable until a live data adapter is connected.

## What changed

- Replaced the permanent sidebar with a single-page workspace and a top-left modal navigation menu. The menu opens over a dimmed/blurred backdrop; select a page or press Escape to close it.
- Added a top execution-mode selector: **Live · Real**, **Live · Paper**, and **Historical · Paper**.
- Added the **Intelligence** workspace. It is read-only and displays the existing agent hierarchy, implementation states and recorded child-run traces. It does not let users force agents to trade.
- Added the Historical Paper configuration: date range, timeframe, markets with archived bars, starting simulation capital, strategy, cost and slippage assumptions, and per-entry allocation.
- Added a backend multi-market historical replay endpoint. It reads stored OHLC bars only, avoids current-bar look-ahead by using the previous completed bar's signal and the next bar's open for simulated entry/exit, stores a summary, and returns aggregate P&L/cost/trade counts without returning trade-level order details.
- Previous historical-paper runs are shown as summary rows only.
- Added automated test coverage for missing-data rejection, date-window replay, summary shape and saved run history.

## Apply on Windows

1. Extract this ZIP directly into `D:\Project - S` and replace files when prompted. This is an overlay; it does not contain `.data`, `.env`, `.venv`, `node_modules`, user credentials or build output.
2. From PowerShell:

```powershell
cd "D:\Project - S"
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\apply-build-0.4.0.ps1
.\scripts\run-tests.ps1
```

3. In another PowerShell window, run the existing dashboard launcher:

```powershell
.\scripts\run-dashboard.ps1
```

Open `http://127.0.0.1:5173`. The backend should already be running using the existing `run-backend.ps1` launcher. API documentation: `http://127.0.0.1:8000/docs`.

4. Build the dashboard once after installing its existing npm dependencies:

```powershell
cd "D:\Project - S\apps\dashboard"
npm run build
```

5. Open **Historical · Paper**. Select the available stored markets, date range and timeframe, enter the simulation capital and assumptions, then run the replay.

## Historical Paper semantics and limitations

- Uses only bars already in the local `bars` archive for the requested symbol, timeframe and date range. It does not download missing bars.
- A selected symbol needs at least 60 bars in the selected window; symbols with fewer bars are reported as skipped. If none qualify, the API returns a validation error.
- Each selected symbol receives an equal sub-account. A symbol without adequate data leaves its share untouched. Each entry uses the configured fraction of that symbol's sub-account.
- Current strategies are the existing baseline `ema_trend` and `rsi_reversion` rules, not a full autonomous multi-agent strategy search.
- Signals use the previous completed bar and simulated fills use the next bar's open. Final open positions are closed at the last available close.
- Cost and slippage are user-entered assumptions applied on both entry and exit. Financing, exchange taxes, broker commissions beyond the entered assumption, contract multipliers, currency conversion, actual lot sizing and broker margin rules are not modeled.
- Amounts are **simulation units**, not INR/USD cash-equivalent results. Do not use this as a profitability claim or investment decision.
- Individual trade/order details are not returned by the historical-paper summary API or shown in the Historical Paper UI.

## Mode behavior

- **Historical · Paper:** enabled for replaying archived OHLC data.
- **Live · Paper:** UI is present, but automated runs are paused until a provider stream is connected. CSV and synthetic data are not treated as live.
- **Live · Real:** locked. No live broker order endpoint or credential integration is added in this release.
- **Logout:** visible in the header, but authentication is not implemented in this local build. Clicking it reports that no session action was taken.

## Tests and build status

The new Python modules were syntax-compiled and the TypeScript/TSX source was transpiled for syntax validation during preparation. A complete test run and Vite production build against the user's existing local checkout have **not** been executed here. Run `scripts/run-tests.ps1` and `npm run build` in `apps\dashboard` after applying the overlay.

## Keep local data and secrets safe

Keep `D:\Project - S\.data` between updates. Never add `.env`, broker passwords, API tokens, private certificates or broker session files to GitHub. Use private local environment variables when data-provider adapters are introduced.
