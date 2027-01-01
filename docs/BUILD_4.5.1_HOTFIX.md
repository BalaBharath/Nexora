# Nexora Build 4.5.1 — Historical Data Quality Gate Hotfix

## Purpose

Fixes a SQLite NOT NULL failure when `upsert_tick_day()` receives a minimal manifest, such as a `FAILED` manifest that omits numeric counters.

## Change

In `apps/api/app/services/tick_archive.py`, omitted or `None` values for the following counters are stored as zero:

- `raw_size_bytes`
- `tick_count`
- `valid_tick_count`
- `invalid_tick_count`

All other manifest fields and existing non-null counter values are preserved. The updater is idempotent and fails closed if the expected source code is not found exactly once.

## Safety

- No provider calls or downloads.
- No archive or database migration.
- No data repair or deletion.
- No change to paper automation or real-execution controls.

## Verification on the project machine

```powershell
.\.venv\Scripts\python.exe .\scripts\apply-build-4.5.1.py
.\.venv\Scripts\python.exe -m pytest tests\test_data_quality.py -q
.\scripts\run-tests.ps1
```

The full test script runs pytest first and only proceeds to the dashboard production build if the backend suite passes.
