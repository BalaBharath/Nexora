# Nexora Build 5.10.0 — Mode-Aware Paper Risk Governance

## Baseline and release policy

Baseline: `BalaBharath/Nexora` `main` at `4b4d41ac074f7bb2de8b805e6c545c85eefc12e0` (Build 5.9.0).

This is a local-first source overlay. Do not commit or push until focused tests, the full project suite, dashboard build, manifest verification, and owner review pass.

## What changes

- Both `LIVE_PAPER` and `HISTORICAL_PAPER` entry submissions now pass through one mode-aware risk decision boundary.
- The shared paper-engine response version is aligned to the 5.10.0 API release (the 5.9.0 API release had left this internal version label at 5.8.0).
- Live-Paper continues to use the existing account-wide portfolio governor, which combines the legacy and unified Live-Paper ledgers and retains its realized-loss/drawdown circuit breaker.
- Historical-Paper receives the same five-open-or-pending-slot and one-open-or-pending-entry-per-pair concentration limits, scoped to the requested `portfolio_key` only.
- Historical-Paper books do not count each other's positions or pending orders. They also do not count Live-Paper positions or pending orders.
- An entry order that has partially filled into an existing open position consumes one position slot, not two. A remaining pending entry without an open linked position consumes one slot.
- Risk-rejected Historical-Paper entries are persisted as `REJECTED` orders with a reason and audit event, matching the Live-Paper order lifecycle.
- `GET /api/paper-engine/risk?mode=LIVE_PAPER` returns the Live-Paper account-wide position and circuit-breaker snapshot.
- `GET /api/paper-engine/risk?mode=HISTORICAL_PAPER&portfolio_key=...` returns a read-only snapshot for one Historical-Paper book.

## Boundaries and limitations

- The existing Historical-Paper OHLC simulator keeps its own daily realized-loss and maximum-drawdown checks in `historical_risk_controls.py`.
- This release does not invent an account-equity value or USD P&L for arbitrary Historical-Paper books. Historical shared-ledger P&L remains quote-currency-specific; it is not combined with the Live-Paper circuit breaker.
- The two modes use the same position-count limits but intentionally retain different account scopes and P&L controls. This is mode-aware consistency, not a claim that every risk metric is identical.
- No historical data is downloaded, no archives are altered, no paper orders are created by the updater, and no broker order is sent.
- `LIVE_REAL` remains unsupported and `LIVE_TRADING_ENABLED` remains false.

## Apply and verify on Windows

From `D:\Project - S`, after extracting the overlay into the project root:

```powershell
.\.venv\Scripts\python.exe .\scripts\apply-build-5.10.py
.\.venv\Scripts\python.exe -m pytest tests\test_paper_mode_risk.py tests\test_portfolio_risk.py tests\test_unified_paper_risk.py tests\test_unified_paper_engine.py tests\test_algorithm_replay.py tests\test_historical_risk_controls.py -q
.\scripts\run-tests.ps1
```

Then run `git diff --check`, review `git status --short`, `git diff --stat`, and verify the manifest using `git hash-object` before requesting approval to push.
