# Nexora Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal

Package revision: FIX1.

Baseline: `main` at `632afbb8e7a259c68e98cf82f1c798374a56de6e` (Builds 5.14–5.18).

## Purpose

Strengthen the existing bid/ask `algorithm_replay` path so one replay behaves as one isolated Historical-Paper portfolio and every simulated execution decision is inspectable after the immediate API response has been lost.

This is an additive integration foundation. It does not replace the point-in-time agent replay, create a new strategy engine, or complete the unified Trading Cockpit.

## Build 5.19 — run-wide Historical-Paper portfolio

Previously, the algorithm replay derived `portfolio_key` from run + symbol + strategy. That allowed each pair/strategy combination to have a separate Historical-Paper position-count book inside what the operator thought was one multi-pair replay.

The replay now creates one key:

`historical-replay:<run_id>`

Every ENTRY and EXIT in the run uses this key. The existing mode-aware paper risk service therefore applies its current limits across the selected symbols and strategies together (currently five concurrent positions overall and one open/pending position per pair). Replays remain isolated from each other and from Live-Paper.

The key and scope are recorded in run configuration, run summary, open-position-at-boundary details and order/position ledger rows. This is a deterministic concurrency/position-count guard; it is not a complete margin, currency-notional or portfolio-loss model.

## Build 5.20 — append-only execution journal

A new SQLite table `algorithm_replay_execution_journal` stores run-linked events:

- `ENTRY`: simulated order and fill identifiers, position, fill price, quote timestamp and fill model.
- `EXIT`: simulated exit order/fill/position identifiers, reason, quote timestamp and fill model.
- `SKIPPED`: execution not attempted or rejected, with its reason and the associated strategy decision.

Every event retains the strategy `decision_id` and `snapshot_sha256`. The table has UPDATE and DELETE triggers; the journal is append-only. The existing paper-engine order, fill, position and lifecycle-event tables remain authoritative for the order state. The new journal links replay decisions to those records; it does not duplicate or replace the paper ledger.

Journal events are written when the replay reaches the corresponding execution/skip outcome. If a process terminates mid-run, the run can remain `RUNNING` or `FAILED`; already-created paper-ledger rows and already-written journal rows are retained. This release does not implement automatic mid-run resume/reconciliation of a process-terminated replay.

## Build 5.21 — detail API and dashboard inspection

`GET /api/algorithm-engine/replays/{run_id}` now returns:

- the persisted point-in-time decisions;
- the complete `execution_journal`;
- filtered `executions` and `skipped_executions` convenience arrays;
- `simulated_only=true` and `live_trading_enabled=false` safety flags.

The Algorithm Engine displays the journal for a newly completed replay and adds an Inspect action for saved runs. The detail table links decisions to the existing paper ledger through order, fill and position IDs.

## What this release does not do

- It does not integrate the independent point-in-time agent replay with order submission.
- It does not add specialist-council approval to the algorithm replay. The existing strategy evaluation remains deterministic EMA/RSI.
- It does not add a full portfolio margin, currency-factor, quote-currency conversion, daily-loss or drawdown model to the Historical-Paper algorithm replay.
- It does not change the existing next-complete-bar last-recorded-quote fill assumption or OHLC stop-first bar-touch limitation.
- It does not add historical timeline/candle markers to the Trading Cockpit.
- It does not download or mutate historical archives.
- It does not send broker orders; `LIVE_TRADING_ENABLED` remains hard-disabled.

## Local verification on Windows

From `D:\Project - S` after extracting this package into the project root:

```powershell
.\.venv\Scripts\python.exe .\scripts\apply-build-5.19-to-5.21.py
.\.venv\Scripts\python.exe -m pytest tests\test_algorithm_replay.py tests\test_algorithm_replay_journal.py tests\test_algorithm_engine_api.py tests\test_unified_paper_engine.py tests\test_paper_mode_risk.py -q
.\.venv\Scripts\python.exe .\scripts\audit-build-5.19-to-5.21.py
.\scripts\run-tests.ps1
```

Then review `git diff --check`, `git diff --stat`, `git status --short`, and the manifest audit output. Do not commit or push until all local tests and the dashboard production build pass and the owner reviews the diff.

The focused multi-pair test uses a temporary pytest database and deterministic fixture bars. It does not touch the user's `.data` archive or call a provider. The sixth pair remains oversold in the fixture, so each repeated entry attempt is individually journaled as a risk rejection; the test checks all of those events rather than assuming only one attempt.
