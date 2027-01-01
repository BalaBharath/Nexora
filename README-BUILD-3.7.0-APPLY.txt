NEXORA BUILD 3.7.0 — PERSISTENT OPPORTUNITY AND DATA-STATE JOURNAL
=================================================================

BASE REVISION
-------------
BalaBharath/Nexora main:
c0ff57b17d9e9e7a5b03bdfd43aad2b056bc906f

PACKAGE CONTENTS
----------------
This ZIP contains a guarded updater and temporary overlay payloads. Extract it
into `D:\Project - S`, preserving the folder structure. Do not extract into the
`apps` folder directly.

APPLY ON WINDOWS
----------------
1. Stop both Nexora backend and frontend terminals.
2. Synchronize and inspect main:

   cd "D:\Project - S"
   git switch main
   git pull --ff-only origin main
   git rev-parse HEAD
   git status --short

   The HEAD must equal the base revision above. Tracked local modifications must
   be committed or safely resolved before applying. Untracked package files are
   expected after ZIP extraction.

3. Extract this ZIP into `D:\Project - S`.
4. Run:

   .\.venv\Scripts\python.exe .\scripts\apply-build-3.7.0.py

   The updater requires main and the exact base SHA. It checks all source anchors
   before writing, refuses tracked local modifications, and is idempotent. On a
   successful apply it removes the temporary `overlay` payload folder.

WHAT CHANGES
------------
- Appends source-scoped candidate detection and no-longer-qualified events to a
  local append-only SQLite journal.
- Records pair data-state transitions (READY, WARMING_UP, STALE_BARS,
  LIVE_FEED_NOT_READY, etc.) only when the state changes.
- A candidate is marked no-longer-qualified only when its pair has a READY
  current 1m snapshot. Stale/disconnected data does not invalidate it.
- Adds API routes under `/api/live-market/opportunity-journal`.
- Adds Start/Pause capture controls and a journal history panel to Trading
  Cockpit. Capture is browser-driven every 15 seconds only while enabled and
  while the cockpit page remains open.
- Updates the product workspace spec and the master handoff TXT.

VALIDATE
--------
Focused tests:

   python -m pytest -q tests\test_opportunity_journal.py

Full backend suite:

   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
   .\scripts\run-tests.ps1

Dashboard production build:

   cd apps\dashboard
   npm run build
   cd ..\..

UI CHECKLIST
------------
1. Start backend and frontend as usual. Open Workspace > Trading Cockpit.
2. Select Live-Paper and connect the intended MT5 broker. Do not start a recorder
   solely for this release unless you intentionally want live quotes recorded.
3. Check the Opportunity & Data-State Journal first while paused. Old events, if
   any, remain visible after reload.
4. Press Start journal. Confirm the capture status changes to CAPTURING · 15s.
5. Confirm a connected source produces data-state transitions and, where
   eligible research candidates exist, CANDIDATE_DETECTED events.
6. Leave it running across a completed 1m candle and verify repeated captures do
   not duplicate the same candidate ID.
7. When fresh READY data no longer contains a previous candidate, check for a
   CANDIDATE_NO_LONGER_QUALIFIED event with its original pair/strategy/reason.
8. Disconnect MT5 or create a stale feed state. Once the journal knows the
   last provider/broker identity from recorded ticks, confirm the data-state
   change is appended and previous candidates are NOT marked no-longer-qualified
   merely because the source is stale/disconnected. Before any source tick has
   ever been recorded, there is no source identity to attach to a journal event.
9. Press Pause journal and confirm new events stop. Switch to Historical-Paper
   and confirm journal history remains viewable but capture controls are absent.
10. Confirm the existing seven-pair monitor and five chart panes still work.

IMPORTANT LIMITS
----------------
- This journal is not push notification delivery, guaranteed alerting, a server
  background worker or a lossless tick recorder. Capture stops when paused or
  when the cockpit page is closed.
- Candidate strength is existing deterministic rule strength, not a calibrated
  win probability or expected return.
- The journal does not approve, create, modify or close paper orders.
- No real account read or real order route is added. `LIVE_TRADING_ENABLED`
  remains hard-disabled.

REVIEW AND DIRECT PUSH TO MAIN
------------------------------
After all checks:

   git status --short
   git diff --check
   git add -A
   git diff --cached --check
   git diff --cached --stat
   git status --short
   git commit -m "Build 3.7: persistent opportunity lifecycle journal"
   git push origin main

The updater itself does not commit, push, create a branch or open a PR.
