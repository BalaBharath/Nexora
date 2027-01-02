# Nexora Builds 5.14–5.18 — Historical Archive Readiness Software

## Release and baseline

- Baseline branch: `main`
- Baseline commit: `a8d49c4f2c5e5d262b8bed9c5a3232c98f2d7e13` (Builds 5.11–5.13, CI Run #32 successful)
- Release target: `5.18.0`
- Active market scope: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD
- Historical source currently implemented: `dukascopy_s3`
- Quote-side derived timeframes: `1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d`

This is a software-readiness release. It does **not** download market data or change the contents of the user's `.data` archive. The final full-history download and laptop run must happen only after the broader product software backlog is implemented and verified.

## Why this combined release exists

Build 4.4 already provides a bounded/resumable acquisition pipeline and Build 4.5 provides a read-only 31-day archive quality audit. These are retained and reused. The gaps addressed here are:

1. A single plan for multi-year ranges without hand-calculating many batches.
2. A sample-based storage estimate that includes existing per-timeframe bar Parquet, not just raw and normalized ticks.
3. A long-range quality audit that invokes the existing strict 31-day checker sequentially.
4. A compact seven-pair/timeframe coverage matrix that keeps missing weekdays, provider no-data, no-tick days and failed tasks visible.
5. A single research-readiness status which does not silently promote missing or failed data to complete.

## Build 5.14 — long-range archive planner

New service: `apps/api/app/services/archive_readiness.py`.

- Accepts one to seven active pairs and one or more supported quote-side timeframes.
- Accepts up to 36,525 calendar days and splits audit scopes into non-overlapping chunks of at most 31 days.
- Reports bounded download and bar-build task counts using the existing pipeline's serial chunk model.
- Uses weekday counts only as an estimate. It does not pretend to know all provider holidays or whether a daily S3 object exists.
- Reads existing manifests through SQLite `mode=ro`; it does not initialize the database.

## Build 5.15 — measured, sample-based storage estimate

For each selected pair, the planner measures up to 90 recent completed, paired raw-BI5 and normalized-Parquet samples. For each selected pair/timeframe it measures up to 90 recent completed bar-Parquet samples.

The estimate includes:

- Raw BI5 files.
- Normalized tick Parquet.
- Each selected derived quote-side timeframe Parquet.

It excludes SQLite/WAL growth, temporary processing files, news archives, PIT/replay ledgers and filesystem overhead. Estimates are extrapolations from observed samples, not guaranteed provider sizes or AWS billing estimates. When any selected dataset has no valid sample, its estimate remains `null`; the planner never converts missing evidence into zero bytes.

The report shows free bytes on the data volume and the local provider/data-rights configuration flags. It does not inspect, return or validate AWS secrets, and does not declare that the provider licence permits the intended use.

## Build 5.16 — full-range read-only quality audit

New CLI: `scripts/audit-forex-archive-range.py`.

- Planning is the default and performs no network request, archive write or database write.
- `--audit` runs the existing Build 4.5 file/manifest validator over successive 31-day chunks.
- Checksum verification is on by default. `--skip-checksums` skips file-content hashing but still performs the existing structural and manifest checks; it is a faster, weaker audit.
- The audit is sequential to bound memory use on the local 8 GB workstation.
- An explicit audit saves its final report under `.data/archive_readiness/`. This report is separate from the authoritative raw, normalized and derived market partitions. Plan-only mode writes no report.

The long-range audit reads the original raw BI5 files, normalized tick Parquet, derived quote-side tick bars and SQLite manifests. It does not repair, rename, re-normalize, delete, overwrite or download anything.

## Build 5.17 — coverage matrix

The range audit returns, per pair:

- Expected weekday sessions as an estimate.
- Complete tick-day manifests.
- Counts by tick-day status (`COMPLETE`, `NO_DATA`, `NO_TICKS`, `FAILED`, missing manifest and other states).
- For each selected timeframe, complete/failed/missing bar-manifest counts, complete bar rows and represented ticks.
- Integrity error and warning counts, plus a bounded list of example findings.

A weekday without a manifest is a coverage warning, not proof that the provider offered a file on that day. A weekend is not counted as a missing weekday session. Provider holidays are not inferred.

## Build 5.18 — explicit research-readiness gate

The audit returns:

- `BLOCKED`: at least one integrity error exists.
- `NO_ARCHIVE_DATA`: no complete tick-day manifest exists in the selected range.
- `READY_WITH_WARNINGS`: stored data exists but missing sessions, no-data/no-tick days or other quality warnings need review.
- `READY`: the selected scope passed the implemented integrity checks without warnings.

Only `READY` sets `research_ready=true`. This is an archive-integrity result for the selected provider/date/pair/timeframe scope. It is not proof of continuous market coverage, a legal data-use right, a profitable strategy or Live-Real readiness.

A dry-run API is added:

- `GET /api/data-ops/readiness-plan?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&symbols=EURUSD,GBPUSD&timeframes=1m,5m,1h`

The endpoint returns the read-only plan only. The full multi-year audit is a CLI operation so a long checksum scan does not occupy an API request worker.

## Windows usage

From `D:\Project - S` after extracting the combined overlay:

```powershell
# 1. Dry-run plan only: no downloads, no archive writes, no database writes.
.\.venv\Scripts\python.exe .\scripts\audit-forex-archive-range.py `
  --start-date 2022-01-01 --end-date 2026-12-31 `
  --symbols EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD `
  --timeframes 1m 5m 15m 30m 1h 4h 1d

# 2. Full read-only audit; checks file checksums and writes one report under .data/archive_readiness.
.\.venv\Scripts\python.exe .\scripts\audit-forex-archive-range.py `
  --start-date 2022-01-01 --end-date 2026-12-31 `
  --symbols EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD `
  --timeframes 1m 5m 15m 30m 1h 4h 1d --audit

# 3. Faster structural audit; weaker than checksum verification.
.\.venv\Scripts\python.exe .\scripts\audit-forex-archive-range.py `
  --start-date 2022-01-01 --end-date 2026-12-31 `
  --symbols EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD `
  --timeframes 1m 5m 15m 30m 1h 4h 1d --audit --skip-checksums
```

Change the example dates to the exact period chosen for the eventual research plan. The example is a plan/audit scope only; it does not start a download.

## Actual acquisition remains a separate, later operator action

The existing acquisition runner remains the download entry point:

`scripts/run-forex-data-pipeline.py`

It already requires all of the following for download execution:

- `--execute --download` on the command line.
- `--acknowledge-requester-pays` and `--confirm-data-rights` on the same command.
- `NEXORA_DUKASCOPY_S3_ENABLED=true` and `NEXORA_DUKASCOPY_DATA_TERMS_CONFIRMED=true` in the private local `.env`.
- `--acknowledge-storage-risk` after reviewing the storage estimate.
- A historical end date before the current UTC date.

The existing pipeline divides work into bounded chunks and reuses verified completed manifests on reruns. A rerun is the current resume mechanism: already-valid day/bar manifests are skipped by their underlying services; incomplete or corrupt tasks are retried/rebuilt according to their status and existing file checks. Inspect pipeline reports under `.data/pipeline_runs/` and run the range quality audit after acquisition.

Dukascopy S3 is Requester Pays. Review the exact applicable dataset terms, intended local use, AWS request/data-transfer charges and free storage capacity before enabling it. A local Boolean flag is not a licence and is not proof that AWS credentials or permissions work.

## Safety boundary

This release and its tests make zero provider requests, download zero historical objects, modify zero market archives and submit zero paper/broker orders. The range planner and quality auditor use SQLite read-only mode. Only the explicitly invoked `--audit` CLI writes its separate JSON report under `.data/archive_readiness/`.

No `.data/`, `.env`, `.venv/`, `node_modules/`, SQLite database, Parquet, BI5, AWS credential or generated report is included in the overlay. `LIVE_TRADING_ENABLED` remains hard-disabled.

## Local validation and publication

1. Update local `main` to the exact 5.13 baseline SHA.
2. Extract the ZIP into `D:\Project - S` preserving paths.
3. Run `scripts/apply-build-5.14-to-5.18.py`.
4. Run `tests/test_archive_readiness.py`.
5. Run `scripts/audit-build-5.14-to-5.18.py`.
6. Run the full `scripts/run-tests.ps1` backend pytest and dashboard production build.
7. Inspect `git diff --check`, `git diff --stat` and `git status --short`; ensure no runtime data or secrets are staged.
8. Ask for approval before a single commit and push to `main`.
9. Verify the push-triggered GitHub Actions run for the exact commit.

Do not call these builds complete until the user's local full validation and final GitHub CI are successful.
