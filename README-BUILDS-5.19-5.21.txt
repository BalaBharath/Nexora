NEXORA BUILDS 5.19–5.21 — HISTORICAL-PAPER PORTFOLIO & EXECUTION JOURNAL
Package revision: FIX1 (corrected updater anchor and risk-rejection test)

Baseline: main @ 632afbb8e7a259c68e98cf82f1c798374a56de6e
Target API/root release: 5.21.0

WHAT THIS PACKAGE ADDS

5.19 — One run-wide Historical-Paper portfolio key shared across every selected symbol and strategy in a replay. The existing portfolio position limits now apply across the full run rather than isolated pair/strategy sub-books.

5.20 — An append-only execution journal for simulated ENTRY, EXIT and SKIPPED outcomes. Every event is linked to the decision ID, point-in-time snapshot hash and any applicable paper order, fill and position IDs.

5.21 — The replay detail API exposes the saved journal and the Algorithm Engine dashboard can inspect current and previously saved replay journals.

SAFETY / SCOPE

- Existing local provider-scoped bid/ask tick-bar archives only.
- No market-data provider calls, historical downloads or archive writes.
- New test orders exist only in the temporary pytest database.
- No broker orders, account reads or real execution.
- LIVE_TRADING_ENABLED remains hard-disabled.
- Existing fill and OHLC protective-exit assumptions are unchanged.
- This does not yet integrate the separate point-in-time agent replay, add the full historical risk model, or put historical event markers in the Trading Cockpit.

APPLY AND VERIFY

From D:\Project - S:

.\.venv\Scripts\python.exe .\scripts\apply-build-5.19-to-5.21.py
.\.venv\Scripts\python.exe -m pytest tests\test_algorithm_replay.py tests\test_algorithm_replay_journal.py tests\test_algorithm_engine_api.py tests\test_unified_paper_engine.py tests\test_paper_mode_risk.py -q
.\.venv\Scripts\python.exe .\scripts\audit-build-5.19-to-5.21.py
.\scripts\run-tests.ps1

Inspect the full local diff and confirm all tests and the dashboard build pass before approving any commit or push.
