## Build 0.6.0 additions

- `apps/api/app/providers/__init__.py` — Historical market-data provider package.
- `apps/api/app/providers/historical.py` — Provider-neutral protocol contract for daily historical tick objects.
- `apps/api/app/providers/dukascopy_s3.py` — Requester Pays S3 daily BI5 transport with atomic raw-file downloads and boto3 credential-chain support.
- `apps/api/app/services/tick_archive.py` — Streaming BI5 decoder, Parquet writer, checksums, SQLite tick-day manifests and coverage summaries.
- `apps/api/app/services/tick_ingestion.py` — Bounded resumable date-range ingestion and explicit provider/data-rights safety gates.
- `apps/api/app/api/routes.py` — Adds tick provider status and tick coverage API endpoints.
- `apps/api/app/core/database.py` — Adds `historical_tick_days` manifest table and indexes using additive `CREATE TABLE IF NOT EXISTS`.
- `apps/api/app/core/config.py` — Loads local `.env` without overriding process variables and adds disabled-by-default Dukascopy settings.
- `apps/api/app/main.py` — Reports API version 0.6.0.
- `scripts/download-forex-ticks.py` — Bounded CLI for planning, listing instruments and ingesting one pair or all seven.
- `scripts/apply-build-0.6.0.py` — Additive schema initialization and idempotent master-handoff/inventory append.
- `tests/test_historical_ticks.py` — Offline BI5 decoder, validation, Parquet and API/manifest tests.
- `data/providers/forex-provider-matrix.json` — Marks Dukascopy adapter implemented but disabled by default; leaves MT5/FRED/GDELT unconnected.
- `docs/BUILD_0.6.0_HANDOFF.txt` — Release handoff appendix for the authoritative master project record.
- `docs/BUILD_0.6.0_INVENTORY_APPENDIX.md` — Inventory entries for the 0.6.0 files and changes.

Functions added: `DukascopyS3Provider.object_key`, `DukascopyS3Provider.list_instruments`, `DukascopyS3Provider.download_daily_file`, `sha256_file`, `point_value_for_symbol`, `raw_tick_path`, `parquet_tick_path`, `iter_bi5_daily_ticks`, `write_bi5_parquet`, `upsert_tick_day`, `get_tick_day`, `get_tick_coverage`, `_now`, `assert_dukascopy_download_enabled`, `ingest_dukascopy_range`, `parse_date`, `build_parser`, `main`.
