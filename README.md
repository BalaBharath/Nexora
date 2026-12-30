# Nexora — Build 0.3.0

**Mode:** local research and simulated paper only. Live trading remains hard-disabled.

Build 0.3.0 adds a practical data-intelligence layer to the existing local research foundation. It does not connect a market-data provider, broker, news service or live execution route.

## What is included

- React/Vite dashboard with the responsive layout and inline SVG navigation icons from the preceding UI updates.
- FastAPI backend and SQLite archive.
- CSV OHLC ingestion with raw-file archiving, row validation, duplicate suppression and import-batch provenance.
- Data Hub page: dataset catalogue, import history, OHLC integrity diagnostics, potential missing-interval report and intraday timeframe derivation.
- Existing market scanning, feature summaries, research baselines, decision trace, backtesting and simplified paper ledger.
- Automated tests for data import, diagnostics and safe aggregation.

## Apply the update on Windows

1. Extract this ZIP directly into `D:\Project - S` and replace existing files when prompted. This is an overlay; it does not contain `.data`, `.env`, `.venv`, `node_modules` or build output.
2. From the project root, run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\apply-build-0.3.0.ps1
.\scripts\run-tests.ps1
```

3. Open the dashboard at `http://127.0.0.1:5173` and select **Data Hub** from the sidebar. The API documentation is at `http://127.0.0.1:8000/docs`.
4. Inspect the catalogue, select a dataset, run the quality report, and optionally derive an intraday timeframe from a lower timeframe.

The update script is idempotent. It modifies only the API route wiring, dashboard navigation, master handoff and file/function inventory. It does not alter `.data` or existing research/position records.

## Data quality semantics

Quality checks are read-only. They identify invalid stored OHLC rows, transitions that do not align to the selected timeframe, and potential missing weekday intervals. The weekend adjustment uses a simple UTC weekday approximation: full Saturday/Sunday intervals are excluded. Provider holidays, Sunday-open windows, broker session boundaries and daylight-saving changes are not modeled. Therefore, a gap is a diagnostic estimate—not a verified provider outage.

## Timeframe derivation

The resampler accepts a lower intraday timeframe and a larger exact-multiple intraday target. It stores only complete UTC-aligned buckets. Open is the first source open; high is the maximum source high; low is the minimum source low; close is the last source close; volume is summed. Resulting rows are labelled `DERIVED` and `resample:<source timeframe>`.

The resampler refuses to write into a target timeframe that already contains bars, preventing imported and derived data from being mixed. Daily resampling is disabled until an explicit session calendar is configured. No input rows are deleted or changed.

## Important limits

- The bundled demo CSVs are synthetic and are only for checking the software flow.
- No live or historical market provider has been selected or connected.
- No provider gap-fill or always-on collector is implemented.
- Existing baseline strategies are research examples, not validated profitable strategies.
- Paper fills remain simplified OHLC-based simulations.
- No live broker adapter or live order endpoint is present. Do not add broker credentials to this build.
- This release is a data-management milestone, not completion of the full autonomous trading roadmap.

## Existing local data

Keep `D:\Project - S\.data` in place between updates. The database and imported CSV archive stay local and are excluded from the source package and Git.
