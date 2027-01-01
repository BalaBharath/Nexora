NEXORA BUILD 3.6.0 — APPLY GUIDE
================================

BASE REVISION
-------------
Repository: BalaBharath/Nexora
Branch: main
Required base commit:
e0a87847a7b7016ce50cf5736bc62e69d765c568

WHAT THIS RELEASE DOES
----------------------
Build 3.6.0 implements the first user-facing version of the discussed product layout:
- Seven pair cards with completed 1-minute candles.
- Existing research candidates order pairs by rule strength, not win probability.
- The top candidate receives focus; the other six remain visible.
- Click any pair to open analysis (left), five timeframe charts (center), and quote/position/order/fill information (right).
- Five charts: 1m, 5m, 15m, 30m and 1h.
- 30m is derived from exactly six consecutive complete 5m bars.
- Existing paper entry / configured stop / target / fill records are drawn when they fit in the visible chart range.
- Live-Paper uses only the connected MT5 provider/broker. Historical and Live-Real use clearly labelled local archive bars; Live-Real remains locked.
- The full agreed product architecture and future work are documented in docs/PRODUCT_WORKSPACE_SPEC.md.

NO BACKEND OR EXECUTION CHANGE
------------------------------
No backend source, route, database schema, Python dependency or JavaScript dependency is added. The page reuses existing API endpoints. It is read-only. No paper order is created, edited or closed from this page. The existing manual bar-build action only processes ticks already recorded locally.

APPLY ON WINDOWS
----------------
1. Stop the Nexora backend and dashboard terminals.
2. Synchronize main and confirm the exact base:

   cd "D:\Project - S"
   git switch main
   git pull --ff-only origin main
   git rev-parse HEAD
   git status --short

   The HEAD must be e0a87847a7b7016ce50cf5736bc62e69d765c568 and there must be no tracked local modifications. Untracked files from this ZIP are expected.

3. Extract the ZIP into D:\Project - S, preserving the overlay, scripts and docs folders.
4. Apply the guarded update:

   .\.venv\Scripts\python.exe .\scripts\apply-build-3.6.0.py

   The updater verifies branch main, exact base SHA and a clean tracked working tree before changing project files. It refuses to overwrite an unrelated existing product-spec file. After copying the new source/docs into place, it removes only its four temporary files under overlay\ so those helpers are not accidentally committed. It does not commit or push.

VALIDATE
--------
Backend regression tests:

   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
   .\scripts\run-tests.ps1

Dashboard production build:

   cd apps\dashboard
   npm run build
   cd ..\..

Then start the backend and frontend and inspect Trading Cockpit:
- Live-Paper: connect MT5 and ensure the recorder has valid ticks. Press the manual build button to build 1m/5m/15m/1h bars.
- Check all seven cards, candidate ranking and source labels.
- Click a pair and inspect 1m/5m/15m/30m/1h chart availability.
- Confirm 30m appears only where six complete 5m intervals exist.
- Confirm entry / SL / TP / fill markers correspond to existing paper records.
- Historical Paper: confirm only local archive bars are shown.
- Live-Real: confirm the locked warning and archive-only labeling remain visible.

COMMIT AND PUSH DIRECTLY TO MAIN
--------------------------------
After all checks pass:

   git status --short
   git diff --check
   git diff --stat
   git add -A
   git diff --cached --check
   git diff --cached --stat
   git status --short
   git commit -m "Build 3.6: seven-pair opportunity monitor and multi-timeframe desk"
   git push origin main

No branch or pull request is used.

RUNTIME DATA PRESERVATION
-------------------------
The package does not include or replace .env, .data, SQLite/WAL files, raw BI5/Parquet archives, MT5 settings, .venv, node_modules, caches, logs or build output.

LIMITS TO REMEMBER
------------------
- Existing candidate strength is not probability and is not persisted as an alert history.
- No autonomous agent execution or automatic order routing is added.
- No global Forex order book or centralized volume is available through this release.
- Historical per-trade replay and equity/drawdown curves remain future work.
- The UI does not execute the stored protection levels; the existing local monitor and its safety limitations remain separate.
- LIVE_TRADING_ENABLED remains false.
