# Nexora Builds 5.5.0–5.7.0 — Unified Live-Paper risk and protection

## Baseline and release policy

Baseline: `BalaBharath/Nexora` `main` at `29ac845e8543ea6ae03a96c5940cc4f92bbf7b0a`.

This is a local-first source overlay. It must be applied and verified locally. No commit, push, PR, broker order, market-data download, or historical-data mutation is part of applying or testing this release.

## Build 5.5.0 — unified Live-Paper currency exposure

- Currency exposure now reads both the legacy `live_paper_positions` ledger and Build 5.4's `paper_engine_positions` ledger in `LIVE_PAPER` mode.
- Unified positions use their remaining open quantity, not original opened quantity.
- Each position remains pinned to its original provider and broker. If a position is not attributable to the currently connected source, the aggregate is reported as `INCOMPLETE`; the service does not silently mark it with a different broker.
- Every position mark and required USD conversion must be fresh and from that same connected source. A missing or stale quote withholds aggregate totals.
- The response identifies legacy and unified position counts and each position's ledger.
- Historical-Paper and real broker accounts are excluded. Exposure reporting is informational; no unconfigured exposure threshold is invented.

## Build 5.6.0 — shared-ledger realized risk events

- Every Live-Paper EXIT fill in the unified paper engine writes an append-only realized-risk event.
- Partial exits are recorded per fill, so their realized P&L is reflected immediately rather than waiting for the entire position to close.
- Entry commission is allocated proportionally across exited quantity; the exit fill's commission and gross P&L are included in that fill's net realized P&L. A remaining partial-entry order is not allowed to continue filling after its position has been reduced; cancel its remaining quantity first so append-only fee allocations remain consistent.
- Quote-currency P&L is converted to USD with a fresh quote from the same provider/broker. USD-quoted pairs use an identity conversion.
- Failed USD conversion is explicitly stored as `UNAVAILABLE`; the existing circuit-breaker policy then blocks new entries until the operator reviews the record and explicitly resets the baseline.
- The existing daily realized-loss and realized drawdown calculations now evaluate legacy and unified Live-Paper realized events together.
- Historical-Paper results remain isolated from the Live-Paper account circuit breaker.

## Build 5.7.0 — unified protected-position monitoring

- The existing explicitly armed protection monitor now includes unified `LIVE_PAPER` positions marked `PROTECTED` in the shared ledger.
- It checks the executable side of the quote (bid for LONG exits, ask for SHORT exits) using the existing protection trigger rules.
- A triggered shared-ledger protection submits a simulated shared-ledger EXIT and uses the monitor's configured slippage and commission assumptions.
- Existing legacy protection handling remains in place.
- The monitor remains stopped by default, requires an explicit start action, stops on source loss/error, and is stopped on API shutdown.
- Historical-Paper protective exits remain controlled by chronological replay and are not sent through the live quote monitor.

## Safety boundaries

- `LIVE_REAL` remains rejected and `LIVE_TRADING_ENABLED` remains hard-disabled.
- No provider is contacted by the new exposure snapshot except the already-connected read-only quote service; the snapshot itself reads locally recorded quotes.
- No historical data is downloaded or rewritten.
- No `.env`, secret, database, `.data`, or user-specific archive is included in the overlay.
- Exposure is not VaR, margin, liquidation value, or a complete account-risk model.
- Paper fills remain simulations and do not model queue priority, market impact, financing, broker rejection, or guaranteed protective execution.

## Apply and verify on Windows

From `D:\Project - S`, after extracting the overlay into the project root:

```powershell
.\.venv\Scripts\python.exe .\scripts\apply-build-5.5-to-5.7.py
.\.venv\Scripts\python.exe -m pytest tests\test_unified_paper_risk.py tests\test_unified_realized_risk.py tests\test_unified_protection_monitor.py tests\test_paper_currency_exposure.py tests\test_paper_circuit_breakers.py tests\test_paper_protection_monitor.py tests\test_unified_paper_engine.py -q
.\scripts\run-tests.ps1
```

The focused test command covers the new integration and related existing regression tests. `run-tests.ps1` is the full backend and dashboard validation path. Do not commit or push unless both complete successfully and the owner has reviewed and approved the local diff. Follow `docs/DEVELOPMENT_WORKFLOW.md`.
