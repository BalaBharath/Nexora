NEXORA BUILD 2.5.0 — APPLY INSTRUCTIONS
=======================================

TARGET
------
Project root: D:\Project - S
Required base commit: 021013743224fee9c087c541663aadb458e4930f
Required branch: build-2.5.0-risk-sizing-20261231

1. Sync local main before extracting the overlay:

   cd "D:\Project - S"
   git switch main
   git pull --ff-only
   git status --short
   git log -1 --oneline

   The main commit must be 0210137 (the full base SHA is checked by the updater).
   Stop if local changes are present; do not reset or discard them.

2. Create the build branch:

   git switch -c build-2.5.0-risk-sizing-20261231

3. Extract this ZIP into D:\Project - S, preserving the folder structure.
   Merge/extract folders; do not extract into an extra nested directory.

4. Apply:

   .\.venv\Scripts\python.exe .\scripts\apply-build-2.5.0.py

5. Validate backend and dashboard:

   .\.venv\Scripts\python.exe -m pytest -q tests\test_paper_risk_sizing.py tests\test_paper_risk_sizing_api.py
   .\scripts\run-tests.ps1
   cd "D:\Project - S\apps\dashboard"
   npm run build
   cd "D:\Project - S"
   git diff --check
   git status --short
   git diff --stat

6. Restart backend/dashboard and inspect Live Paper > Risk-based position size.
   Connect MT5, start the recorder and wait for fresh valid quotes. Test the
   calculator with your own paper assumptions only. A successful calculation
   does not open a position; it only suggests base units and fills the quantity
   field when portfolio preflight passes.

7. Review the diff. Ensure .env, .data, SQLite files/WAL, .venv, node_modules,
   archives, logs and credentials are not staged. Commit/push only after the
   tests and production dashboard build pass.

SAFETY
------
No broker order endpoint, account-info request, order_send call, auto-execution,
market-data download or change to LIVE_TRADING_ENABLED is part of this build.
