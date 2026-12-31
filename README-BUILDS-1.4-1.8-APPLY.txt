NEXORA BUILDS 1.4.0–1.8.0 — COMBINED OVERLAY
===========================================

BASE REVISION
-------------
This package was prepared against BalaBharath/Nexora main at:
5ee13cd97c0c43a4bfd616697040e84d5d190156

WHAT THIS UPDATE DOES
---------------------
1.4.0 — Fixes the obsolete Live · Paper blocker and wires the real MT5 quote
        bridge, tick recorder, paper simulator and readiness diagnostics into
        the main live-paper workspace. New fills require an active provider;
        closes require the same active broker source.
1.5.0 — Adds completed-live-bar features (EMA20/50, RSI14, ATR14, returns,
        volatility, directional efficiency and spread behaviour).
1.6.0 — Adds deterministic, explainable market-regime labels.
1.7.0 — Adds three research-only strategy candidate families.
1.8.0 — Adds transparent candidate ranking across the seven Forex pairs.

APPLY ON WINDOWS
----------------
1. Extract the ZIP into D:\Project - S and choose Replace when prompted.
   The ZIP does not contain .env, .data, .venv, node_modules or your local DB.
2. Open PowerShell:

   cd "D:\Project - S"
   Set-ExecutionPolicy -Scope Process Bypass
   .\.venv\Scripts\python.exe .\scripts\apply-build-1.4-to-1.8.py
   .\scripts\run-tests.ps1

3. Restart the Nexora backend and dashboard. Keep MT5 signed in manually.
4. Select Live · Paper. Connect MT5, start recording, wait for a fresh valid
   pair quote, then open and close a small simulated paper position.
5. Confirm the readiness panel changes from WAITING FOR LIVE QUOTE to
   LIVE QUOTE READY, then inspect the fill audit trail and Intelligence panel.
6. Only after the full tests and UI checks succeed, inspect Git changes and
   commit/push to main. Check `git status` and `git diff --cached` to ensure
   .env, .data, .venv and local runtime files are not staged.

IMPORTANT
---------
- The paper simulator is simulated-only. No MT5 order or position call exists.
- The intelligence panel is read-only. Strategy candidates do not place or
  close paper fills.
- A minimum of 50 completed bars is required per pair/timeframe before
  features become READY: about 50 active minutes for 1m, 250 for 5m, and
  progressively longer for 15m/1h. 1m is built by the recorder; build higher
  timeframes explicitly in its panel. A no-candidate result is normal.
- Build 1.8 ranks a heuristic rule-strength score, not expected profit,
  probability or validated performance.
- Existing synthetic demo OHLC bars are not genuine Forex market history and
  are not used by the live-intelligence feature pipeline.
- MT5 tick retrieval is polling-based, not guaranteed-lossless streaming.
- The master TXT at `Everything about project\Everythign about Project.txt`
  is updated in place by the apply script; its existing project history is
  preserved and the new release/inventory appendix is added.

VALIDATION DISCLOSURE
---------------------
This overlay was statically inspected against the GitHub main source revision.
The source checkout, your local MT5 terminal, .env and .data are not mounted in
this build environment. Run the supplied local test/build script and verify
the real MT5 workflow on your machine before committing the update.
