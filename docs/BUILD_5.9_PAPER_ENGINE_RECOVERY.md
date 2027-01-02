# Nexora Build 5.9.0 — Paper Engine Recovery and Reconciliation

## Baseline and release policy

Baseline: `BalaBharath/Nexora` `main` at `918c6214e85d51e65c69c48caca3511c90e345d1` (Build 5.8.0).

This is a local-first source overlay. It does not write to GitHub. Do not commit or push until focused tests, the full project suite, dashboard build, manifest audit, and owner review pass.

## What this build adds

- A full-ledger consistency scan for paper orders, fills, positions and recorded lifecycle events.
- Checks that order filled quantities and average prices match their fill records.
- Checks that every position's total and remaining quantities, average entry, commissions and realized gross P&L agree with its entry and exit fills.
- Detects missing/orphan order, position and event references, invalid fill values, incompatible states, over-fills and over-exits.
- Reports pending orders and open positions separately from integrity failures. A pending practice order is not automatically labelled an error.
- Persists each reconciliation result in a separate append-only audit table, with a deterministic SHA-256 digest of the inspected ledger snapshot.
- Adds APIs to run a reconciliation and retrieve previous reports.

## API

- `POST /api/paper-engine/reconciliation/run` — scan the full paper ledger and store a report.
- `GET /api/paper-engine/reconciliation/runs?limit=50` — list recent audit reports.
- `GET /api/paper-engine/reconciliation/runs/{run_id}` — retrieve one report and its findings.

## Recovery and safety behaviour

The original orders, fills, positions and lifecycle events remain the authoritative records. Build 5.9 does not rewrite, cancel, recreate, or otherwise repair them automatically. This is intentional: a reconciliation finding must be reviewed before any correction is considered. The report is diagnostic, not an instruction to resume, close or create an order.

The inspection runs against one SQLite transaction snapshot. It writes only the separate reconciliation audit record. It does not call a market-data provider, query broker account state, download historical data, modify market archives, create paper orders, or send broker orders. `LIVE_REAL` remains unsupported and `LIVE_TRADING_ENABLED` remains false.

After a restart, an operator can run the reconciliation endpoint to inspect what remains persisted: outstanding orders, open positions and any ledger inconsistencies. A clean report does not prove profitability, market-data quality, broker connectivity or live-trading readiness.

## Local apply and validation on Windows

From `D:\Project - S` after extracting this overlay into the project root:

```powershell
.\.venv\Scripts\python.exe .\scripts\apply-build-5.9.py
.\.venv\Scripts\python.exe -m pytest tests\test_paper_engine_reconciliation.py tests\test_order_lifecycle_reliability.py tests\test_unified_paper_engine.py tests\test_live_paper_unified_integration.py -q
.\scripts\run-tests.ps1
```

Then inspect `git diff --check`, `git status --short`, `git diff --stat`, manifest hashes, and ensure `.env`, `.data`, SQLite databases, `.venv`, `node_modules`, credentials and market archives are absent. Do not commit or push until local validation passes and the owner explicitly approves.
