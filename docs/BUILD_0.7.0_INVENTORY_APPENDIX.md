## Build 0.7.0 additions

### New and changed files

- `.github/workflows/ci.yml` — Runs backend pytest and the Vite production build for pushes and pull requests to `main`.
- `README.md` — Updated installation, tick aggregation, research API, resource limits and release boundaries.
- `apps/api/README.md` — Updated API run and Build 0.7.0 capability description.
- `apps/api/app/api/tick_research.py` — Validates read-only coverage/bar-preview requests and quote-side historical backtest requests.
- `apps/api/app/main.py` — Registers the tick-research router and reports release 0.7.0.
- `apps/api/app/providers/dukascopy_s3.py` — Supports explicit forced source refresh and checks the downloaded byte count against S3 ContentLength.
- `apps/api/app/providers/historical.py` — Adds the optional `force_download` argument to the provider-neutral daily tick protocol.
- `apps/api/app/services/tick_archive.py` — Adds normalizer-version inspection and monotonic timestamp validation; preserves and flags consecutive duplicate source records.
- `apps/api/app/services/tick_ingestion.py` — Adds raw/Parquet checksum and normalizer-version checks before idempotent skip; can re-normalize retained raw files on a normal ingestion run.
- `apps/api/app/services/tick_bars.py` — Aggregates valid quotes into UTC bid/ask/mid/spread OHLC bars, maintains provider-scoped daily manifests and performs bounded verified reads.
- `apps/api/app/services/tick_maintenance.py` — Re-normalizes retained raw BI5 files locally without network access.
- `apps/api/app/services/tick_research.py` — Runs EMA/RSI research on tick-derived bars using bid/ask-side fills, adverse slippage and additional commission assumptions.
- `apps/dashboard/src/TickResearchPanel.tsx` — Shows provider-scoped derived-bar coverage inside the Data Hub.
- `docs/ARCHITECTURE.md` — Describes the Build 0.7.0 tick-to-bar and quote-side research path.
- `docs/IMPLEMENTATION_STATUS.md` — Reconciles implemented capabilities and remaining limitations.
- `docs/BUILD_0.7.0_HANDOFF.txt` — Release handoff addendum for the authoritative master TXT.
- `docs/BUILD_0.7.0_INVENTORY_APPENDIX.md` — This source/function inventory appendix.
- `pyproject.toml` — Updates package metadata to version 0.7.0.
- `scripts/apply-build-0.7.0.py` — Applies the additive SQLite schema, API/UI wiring and handoff/inventory updates.
- `scripts/build-forex-tick-bars.py` — Runs bounded local tick-to-bar aggregation without network access.
- `scripts/rebuild-forex-tick-archive.py` — Rebuilds normalized Parquet locally from raw retained BI5.
- `tests/test_tick_research.py` — Exercises normalizer ordering, duplicate handling, UTC aggregation, idempotency, provider isolation, quote-side fills, read bounds and API validation.

### New named Python definitions

`apps/api/app/api/tick_research.py` — 5 definitions:
- `coverage(provider_id)` — Returns provider-scoped coverage so OTC sources cannot be blended.
- `bars(symbol, timeframe, start_date, end_date, limit)` — Returns bounded UTC tick-derived bars.
- `backtest(request)` — Validates and executes a historical quote-side research run.
- `backtests(limit)` — Lists persisted tick-research summaries.
- `TickBarBacktestRequest.normalize_symbol(value)` — Normalizes a pair identifier before service validation.

`apps/api/app/services/tick_archive.py` — 1 added definition:
- `parquet_normalizer_version(path)` — Reads the normalizer marker from a Parquet file without loading the full archive.

`apps/api/app/services/tick_ingestion.py` — 1 added definition:
- `_archive_is_current(existing, raw_path, parquet_path)` — Verifies raw and normalized SHA-256 values and the normalizer version before skipping a completed day.

`apps/api/app/services/tick_bars.py` — 11 definitions:
- `tick_bar_path(...)` — Resolves the provider/pair/timeframe/day Parquet partition.
- `_safe_data_path(path)` — Prevents archive reads from escaping the configured data directory.
- `iter_valid_ticks(path, session_date)` — Streams validated ticks from one daily Parquet partition.
- `_new_bar(...)` — Creates a bid/ask/mid/spread OHLC bucket from the first quote.
- `_update_bar(bar, tick)` — Updates quote OHLC, average spread and quote-volume totals.
- `aggregate_tick_day(...)` — Converts valid ticks into UTC-aligned bars without filling empty buckets.
- `_write_bars_atomic(bars, output_path)` — Writes compressed Parquet through a temporary file and atomic replacement.
- `upsert_tick_bar_day(record)` — Persists the daily aggregation manifest.
- `build_tick_bars_range(...)` — Builds or verifies bounded day partitions for selected timeframes.
- `get_tick_bar_coverage(provider_id)` — Returns pair/timeframe coverage for exactly one provider.
- `read_tick_bars(...)` — Reads hash/version-verified bars within the 10,000-row limit.

`apps/api/app/services/tick_maintenance.py` — 1 definition:
- `rebuild_tick_archive_from_raw(symbol, start_date, end_date)` — Re-normalizes existing BI5 files without making S3 requests.

`apps/api/app/services/tick_research.py` — 6 definitions including a nested helper:
- `_signal_for_execution_index(...)` — Computes a signal from completed bars strictly before the execution bar.
- `_quote_fill(...)` — Simulates entry/exit at the appropriate bid/ask quote with adverse slippage.
- `_close_fill(...)` — Marks or closes a position at the appropriate bid/ask close.
- `run_tick_bar_backtest(...)` — Runs the bounded research simulation and persists its summary.
- `close_position(...)` — Nested helper that realizes the simulated position and commission.
- `list_tick_research_backtests(limit)` — Lists persisted tick-derived research results.

`apps/api/app/providers/dukascopy_s3.py`, `apps/api/app/providers/historical.py`, `apps/api/app/main.py` — Existing definitions were updated but no additional named definitions were introduced in these files.

### New scripts and tests

- `scripts/apply-build-0.7.0.py` — `patch_once`, `main` (2 named definitions).
- `scripts/build-forex-tick-bars.py` — `parse_date`, `main` (2 named definitions).
- `scripts/rebuild-forex-tick-archive.py` — `parse_date`, `main` (2 named definitions).
- `tests/test_tick_research.py` — 15 named definitions: `_utc_midnight_ms`, `_tick_rows`, `_setup_temp_archive`, `_write_source_ticks`, `test_normalizer_keeps_timestamp_watermark_monotonic_and_flags_duplicate`, `test_out_of_day_timestamp_does_not_poison_ordering_watermark`, `test_daily_backtest_window_can_exceed_one_aggregation_batch`, `test_tick_bar_aggregator_builds_bid_ask_mid_and_spread_ohlc`, `test_tick_bar_build_is_idempotent_and_coverage_is_pair_timeframe_scoped`, `test_tick_bar_coverage_never_mixes_provider_sources`, `test_tick_research_read_window_supports_daily_history`, `test_tick_backtest_uses_ask_for_long_entry_and_bid_for_long_exit`, `test_tick_backtest_refuses_silent_bar_truncation`, `test_tick_research_api_coverage_and_backtest_validation`, `test_tick_derived_bars_endpoint_returns_empty_before_archive`.

### New named TypeScript / TSX definition

- `apps/dashboard/src/TickResearchPanel.tsx` — `TickResearchPanel` component (1 named definition).

### Updated inventory totals

Based on the Build 0.6.0 inventory counts plus the 46 added Python definitions and one added TSX component: 167 Python definitions (117 application, 39 tests/fixtures, 11 updater/tooling), 26 TypeScript/TSX definitions, 193 total named definitions. The repository contained 103 tracked blobs at the Build 0.6.0 source baseline; Build 0.7.0 adds 12 new tracked source/documentation/workflow files, for 115 tracked blobs after the update. Runtime `.data`, `.env`, environments, package caches and generated outputs are not included.
