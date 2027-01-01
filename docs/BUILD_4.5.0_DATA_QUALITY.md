# Nexora Build 4.5.0 — Historical Data Quality Gate

## Purpose

Build 4.5.0 adds an integrity audit over the local historical Forex archive created by Build 4.4.0. It reads the existing SQLite daily manifests through a SQLite `mode=ro` connection, plus raw BI5 files, normalized tick Parquet and derived quote-side tick-bar Parquet. It does not initialize or write the database, fetch provider data, change files, repair rows, or submit broker orders.

The intent is to answer a prerequisite question before research: do the files and manifests in this selected date/pair/timeframe window agree, and what known quality/coverage gaps remain?

## What is checked

For every completed daily tick manifest, the audit checks that the raw and normalized files exist under the configured `.data` directory. Raw file size is reconciled with the manifest. SHA-256 manifest values are format-checked on every run, and file contents are hashed by default for both raw BI5 and normalized Parquet. Parquet inspection is streamed in bounded batches rather than loading a complete daily file into memory.

Normalized tick checks include required columns, row count, provider/pair/session identity, normalizer version, UTC session-day timestamps, validation-status counts, valid/invalid counts and first/last event timestamps. For valid records, it checks finite positive quotes, non-crossed bid/ask, non-negative finite quote-volume fields, and reports spread and maximum valid-quote gap statistics. Invalid source ticks are preserved and reported; they are not silently relabelled as valid.

For each selected timeframe, derived-bar checks include file existence, optional SHA-256, Parquet schema and row count, provider/pair/timeframe/session identity, aggregation/normalizer versions, UTC bucket alignment, first/last event placement, strict bucket ordering, tick totals, manifest first/last bucket timestamps, finite and internally consistent bid/ask/mid/spread OHLC, positive price fields, non-negative spread fields, opening/closing quote integrity and valid mean spread.

The audit also verifies that a bar manifest references the normalized tick Parquet checksum recorded for that day, that derived bars are not orphaned from their completed source tick day, and that `NO_VALID_TICKS` agrees with the source manifest. This is a provenance link between the daily tick file and each derived timeframe file.

## Status semantics

| Status | Meaning |
|---|---|
| `EXPECTED_WEEKEND` | No daily tick manifest on Saturday or Sunday. This is not counted as a failed provider session. |
| `MISSING_MANIFEST` | No daily tick manifest on a weekday. It is a coverage warning, not proof that the provider had data available. |
| `NO_DATA` | The provider returned no daily object. |
| `NO_TICKS` | A daily object was present but decoded to no tick records. |
| `FAILED` | The ingestion operation recorded a failure. |
| `COMPLETE` | A manifest says data was stored; the audit still verifies the referenced files and contents. |
| `BLOCKED` | At least one failure, unsafe/missing file, checksum mismatch or content/manifest inconsistency was found. |
| `READY_WITH_WARNINGS` | Integrity checks passed but warnings remain, such as missing weekdays, provider no-data days, missing timeframe manifests or invalid source records. |
| `READY` | The selected scope passed the implemented integrity checks with no warning recorded. |
| `NO_ARCHIVE_DATA` | No completed tick day exists in the selected scope. |

`READY` is not a guarantee of continuous market coverage, a globally consolidated Forex quote history, public availability at the historical timestamp, a strategy's profitability, or readiness for real-money trading. The S3 dataset remains provider-specific. Quote-volume fields are source fields, not global traded volume.

## Limits and execution

One audit is limited to 31 calendar days, the existing bounded aggregation window. For a longer history, run adjacent date windows separately. All pairs and timeframes may be selected, but start with one pair and a short date range on an 8 GB machine.

Checksum verification is enabled by default. `--skip-checksums` skips hashing file contents for faster structural inspection, but still checks checksum formatting, path containment, file presence, Parquet schemas/rows/values and manifest consistency. The API exposes the same control using `verify_checksums=false`.

CLI example:

```powershell
.\.venv\Scripts\python.exe .\scripts\audit-forex-data-quality.py `
  --start-date 2024-01-01 --end-date 2024-01-31 `
  --symbols EURUSD --timeframes 1m 5m 15m 30m 1h 4h 1d
```

API example:

```text
GET /api/data-ops/quality?start_date=2024-01-01&end_date=2024-01-31&symbols=EURUSD&timeframes=1m,5m,15m,30m,1h,4h,1d
```

The endpoint is synchronous and the audit query uses a read-only SQLite connection. The standalone CLI does not initialize or mutate the database; the existing Nexora database must already exist. Avoid running many full-range checksum audits concurrently on the same laptop.

## Apply and verify

From `D:\Project - S`, after extracting the Build 4.5.0 ZIP:

```powershell
.\.venv\Scripts\python.exe .\scripts\apply-build-4.5.0.py
.\.venv\Scripts\python.exe -m pytest tests\test_data_quality.py -q
.\.venv\Scripts\python.exe -m pytest -q
```

Then use the project's normal combined test/build command:

```powershell
.\scripts\run-tests.ps1
```

The dashboard is not changed by this build; its production build should remain green. Check `git status --short` after verification and keep `.data`, `.env`, `.venv`, `node_modules`, generated reports, Parquet, raw BI5 and Python caches out of Git.

## Safety boundaries

This build does not enable or initiate Dukascopy downloads. The 4.4 provider-rights, Requester Pays, local AWS credentials and storage acknowledgements remain unchanged. This audit does not decide whether the S3 data licence permits a particular use. Live-Paper behavior is untouched. Live-Real order execution remains hard-disabled.
