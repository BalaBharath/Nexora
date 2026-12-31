NEXORA BUILDS 2.3.0–2.4.0 — COMBINED OVERLAY
===========================================

BASE REVISION
-------------
BalaBharath/Nexora main:
2ecd0fa67b797c2d271cecb692a9d4b904560d23

WHAT THIS RELEASE ADDS
----------------------
2.3.0 — Portfolio concentration governor for the live-paper ledger:
        maximum five concurrent open positions and one open position per pair.
2.4.0 — Risk visibility in Data Hub, read-only portfolio snapshot endpoint,
        paper-entry preflight endpoint, and an atomic guard inside the existing
        live-paper order transaction.

APPLY ON WINDOWS
----------------
1. Confirm your local main is at the exact base revision above and has no
   uncommitted changes. Do not reset or discard local work.
2. Extract the ZIP into D:\Project - S.
3. Open PowerShell:

   cd "D:\Project - S"
   Set-ExecutionPolicy -Scope Process Bypass
   .\.venv\Scripts\python.exe .\scripts\apply-build-2.3-to-2.4.py
   .\scripts\run-tests.ps1

4. Build the dashboard:

   cd "D:\Project - S\apps\dashboard"
   npm run build
   cd "D:\Project - S"

5. Start Nexora and inspect Data Hub > Paper portfolio risk. Check the open
   positions and confirm the displayed limits. Do not create trades merely to
   test the limit if you do not want paper positions in your local ledger.
6. Verify:

   git diff --check
   git status --short
   git diff --stat

   Ensure .env, .data, .venv, node_modules and local databases are not staged.
   Commit and push only after local tests and dashboard build pass.

API
---
GET  /api/risk/portfolio
POST /api/risk/paper-preflight

SAFETY AND LIMITATIONS
----------------------
- New live-paper entries are checked against the open-position count and
  per-pair concentration limit inside the SQLite transaction that creates the
  simulated order. Replayed idempotent orders are returned before the new-entry
  check and do not create another position.
- The policy is a conservative concentration guard, not a complete portfolio
  risk model. It does not calculate common-currency exposures, stop-distance
  sizing, account-currency P&L, leverage, margin, financing, daily loss or
  drawdown circuit breakers.
- The guard applies only to the live-quote paper ledger. Historical paper is
  unchanged. No strategy is automatically connected to paper execution.
- No broker order endpoint is added. Real execution remains hard-disabled.
- The updater makes no network calls and does not download market/news data.

VALIDATION DISCLOSURE
---------------------
The overlay contains focused policy tests and a safe, exact-base updater.
Run the complete local pytest suite and dashboard production build before
pushing. GitHub Actions must pass after the push.
