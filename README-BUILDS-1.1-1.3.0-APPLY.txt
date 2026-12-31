NEXORA BUILDS 1.1.0–1.3.0 — COMBINED OVERLAY APPLY GUIDE
========================================================

This ZIP contains three consecutive releases in one cumulative update:
1.1.0 continuous MT5 tick-history recorder, 1.2.0 completed quote-derived
bars, and 1.3.0 explicit-parameter simulated-only paper fills.

BEFORE EXTRACTING
-----------------
- Keep your connected MT5 terminal installed and signed in.
- Stop Nexora backend and dashboard with Ctrl+C in their PowerShell windows.
- Do not delete or move .env or .data.

APPLY ON WINDOWS
----------------
1. Extract this ZIP directly into D:\Project - S and choose Replace when
   Windows asks. The ZIP deliberately excludes .env, .data, .venv,
   node_modules, caches and generated build output.
2. Open PowerShell and run:

   cd "D:\Project - S"
   .\.venv\Scripts\python.exe scripts\apply-build-1.3.0.py

3. Confirm the updater reports that the combined overlay applied successfully.
4. Run backend tests:

   .\.venv\Scripts\python.exe -m pytest

5. Build the dashboard:

   cd apps\dashboard
   npm run build
   cd ..\..

6. Only after both commands succeed, start the backend in one PowerShell:

   cd "D:\Project - S"
   .\scripts\run-backend.ps1

   Start the dashboard in a second PowerShell:

   cd "D:\Project - S"
   .\scripts\run-dashboard.ps1

OPERATE THE RECORDER
--------------------
1. Keep MT5 open, signed in and connected to the same server whose timestamp
   offset is configured in .env.
2. Open Nexora Data Hub and click Connect MT5 in the existing quote panel.
3. In the new MT5 Tick Recorder panel, click Start recording.
4. Leave Nexora and MT5 running while recording. The default poll interval is
   one second, with a bounded history request per pair. Watch per-pair counts,
   age, feed status and poll errors.
5. Stop recording when collection is not needed. Tick archives grow in .data;
   there is no automatic pruning.
6. Completed 1m bars are built periodically. Select 5m, 15m or 1h and click
   Build completed bars to request those timeframes. Only closed UTC buckets
   with valid quote ticks are emitted; quiet periods do not create fake bars.

PAPER-ONLY SIMULATOR
--------------------
The Live Paper Trading panel is a separate research tool. It does not trade
automatically. First record fresh valid ticks. Then enter the pair, LONG/SHORT,
quantity in base-currency units, slippage bps per side, and commission bps per
side. These assumptions are required; zero is accepted only when typed
explicitly. Entry/exit uses the appropriate bid/ask side. Results are in the
pair's quote currency, not your account currency. Exit requires separate
slippage and commission inputs.

This simulator does not model margin, leverage, financing, conversion, partial
fills, queue priority, liquidity impact or broker execution. It does not call
MT5 order_send, request account data, or send orders. LIVE_TRADING_ENABLED
remains hard-disabled.

VALIDATION STATUS
-----------------
Read docs/VALIDATION_NOTES_BUILDS_1.1_TO_1.3.0.txt for the exact checks
already run and the full-project / live-terminal checks still required on your
Windows machine.

IMPORTANT LIMITS
----------------
- MT5 copy_ticks_from is bounded historical retrieval polled repeatedly. It is
  not a guaranteed lossless or exchange-grade stream. Network/terminal/API
  limits, CPU scheduling and returned batch caps can leave gaps.
- Data, bars and quotes are source-scoped by provider and broker label; feeds
  are not blended into a synthetic consolidated FX tape.
- Broker-server UTC offset is explicitly configured and must be rechecked if
  the user changes server/broker or the server changes its seasonal clock.
- Tick volume/count is not traded volume or market depth.
- Live bars are not yet used by the strategy orchestrator.
- Do not infer profitability or readiness for real execution from simulated
  fills or the appearance of valid quote data.

GIT WORKFLOW AFTER VALIDATION
-----------------------------
After tests, dashboard build and manual MT5 recorder validation succeed:

   cd "D:\Project - S"
   git status
   git diff --check
   git add -A
   git diff --cached --check
   git diff --cached --stat

Check that .env, .data, .venv and credentials are NOT staged. Then:

   git commit -m "Add MT5 recorder, live bars and paper simulator"
   git push origin main

The updater never commits or pushes automatically.
