NEXORA BUILDS 1.9.0–2.2.0 — COMBINED OVERLAY
===========================================

BASE REVISION
-------------
Prepared against BalaBharath/Nexora main:
b049334220b2889296cf09a81866c67c59359e37

WHAT THIS UPDATE ADDS
---------------------
1.9.0 — Local storage/coverage accounting for BI5, tick Parquet, tick bars,
        GDELT raw archives, SQLite and other .data files; per-pair measured
        archive rates; bounded sample-based acquisition dry-run.
2.0.0 — Bounded batch import of already-built local tick-derived mid bars into
        the immutable point-in-time archive for up to seven pairs.
2.1.0 — Baseline/2x/3x commission and adverse-slippage sensitivity runs using
        the existing provider-scoped bid/ask tick-bar backtester.
2.2.0 — Expanding chronological train/validation/out-of-sample folds with
        per-window metrics and a SHA-256 dataset digest.

The current master project TXT is updated in place by the apply script with
this release plus the deferred visual workspace and storage discussion.

APPLY ON WINDOWS
----------------
1. Extract the ZIP into D:\Project - S. The ZIP contains additive files and an
   updater; it does not contain .env, .data, .venv, node_modules or a database.
2. Open PowerShell:

   cd "D:\Project - S"
   Set-ExecutionPolicy -Scope Process Bypass
   .\.venv\Scripts\python.exe .\scripts\apply-build-1.9-to-2.2.py
   .\scripts\run-tests.ps1

3. Restart the Nexora backend and dashboard.
4. Open Data Hub:
   - Refresh Historical Data Operations and verify local file sizes/coverage.
   - Run a dry-run historical download plan. It must report zero network
     requests. The plan does not download data or estimate AWS billing.
   - If local complete tick-derived bars already exist, test a short PIT batch
     import (for 1m, keep the date window very short; the 10,000-bar guard is
     intentional; 5m is a practical first check).
   - Run Cost Sensitivity only on a date range with complete tick-derived bars.
   - Run Walk-forward only when at least 600 usable tick-derived bars exist in
     the selected pair/timeframe/date range.
5. Review the generated result panels and saved experiment history.
6. Verify:

   git status --short
   git diff --check
   git diff --stat

   Ensure .env, .data, .venv and node_modules are not staged. Commit and push
   only after the full local test suite and manual UI checks pass.

IMPORTANT SAFETY / DATA LIMITS
------------------------------
- This updater itself makes no provider requests. Dashboard storage refresh,
  dry-run plan and local PIT import make no S3/news-provider requests.
- Historical Dukascopy downloads remain a separate command-line operation.
  Review current provider terms and AWS Requester Pays charges first, then
  use the pre-existing explicit .env flags and CLI acknowledgement switches.
  Never paste AWS credentials or .env into chat.
- 2.0 imports mid-price bars into PIT. Quote-side backtests continue to use
  bid/ask tick-derived bar files and do not read synthetic demo candles.
- 2.1 spread is represented by bid/ask fills; commission is additional.
  Slippage is a deterministic adverse assumption, not measured market impact.
- 2.2 performs no model fitting or parameter optimization. Its training and
  validation segments are diagnostics; only later windows are OOS tests.
  Each segment starts flat and is flattened at its end.
- The backtester is tick-derived quote-bar simulation, not individual-tick
  order replay, order-book depth, queue, latency or full broker execution.
- Live trading remains hard-disabled. No live broker order endpoint is added.
- TradingView-style visual workspace across Live Real / Live Paper /
  Historical Paper is documented as a deferred later-stage requirement and
  is not implemented in this package.

VALIDATION DISCLOSURE
---------------------
Validation completed in the isolated build workspace:
- Python bytecode compilation passed for every new backend module, updater and
  both new test modules.
- Both new TSX panels passed TypeScript syntax transpilation.
- The updater was applied twice to a Git-base fixture; router/panel wiring,
  version headers and master-TXT appendix remained idempotent.
- Focused service smoke tests passed for local byte accounting, dry-run plans,
  batch PIT import, 1x/2x/3x cost propagation, five-fold walk-forward storage,
  API route construction and Pydantic request schemas.

The complete existing Nexora repository and local .data archive were not
mounted in this build environment. Therefore the full project pytest suite,
full Vite production build and real MT5 workflow have NOT been run here. Run
the supplied local test command and inspect the UI before pushing.
