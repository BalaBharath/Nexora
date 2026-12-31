# Nexora Forex architecture — Build 1.0.1

## Runtime

Single-user local modular monolith: FastAPI, SQLite in WAL mode, raw source archives and partitioned Parquet under `.data/`, plus a React/Vite dashboard. Local `.env`, runtime archives and generated artifacts remain outside release overlays.

## Active universe

EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD only. Legacy non-Forex records remain available for audit but are excluded from active instrument views.

## Temporal facts and bars

The point-in-time store is additive and separate from legacy `events` and `bars` tables. Legacy records are not assigned invented historical-availability metadata. A point-in-time fact/bar retains its source identity, source revision, event/open/close times, explicit availability timestamps, server-observed time, ingestion time, payload hash and superseded-record reference.

All temporal records are append-only. A correction is inserted as a new revision; the prior version remains queryable. As-of retrieval chooses the latest revision that had become available under the selected policy at the simulated time.

### Timestamp policy

- `event_time`: occurrence/effective time; not an availability timestamp.
- `published_at`: source publication timestamp.
- `public_available_at`: operator-declared public release time, required for `PUBLIC_INFORMATION_REPLAY`.
- `source_available_at`: explicit provider/source timestamp, required for `SOURCE_TIMESTAMP_RECONSTRUCTION`.
- `observed_at`: server-assigned first observation on ingestion, required for `NEXORA_OBSERVED_REPLAY`.
- `ingested_at`: actual persistence time, kept separately for audit.

Unknown times are excluded from the corresponding strict policy. The source-timestamp mode is deliberately labelled reconstruction; it does not claim Nexora or a public reader actually observed the data at that historical instant.

A market bar is additionally gated on `bar_close_time <= simulated_at`. The chosen availability timestamp must also be at or before the simulated time. An hourly bar opening at 09:00 cannot expose its completed OHLC before its close and subsequent availability time.

## Historical multi-agent replay

`historical_replay.py` creates a session and advances over chronological eligible bar-availability instants. For each instant:

1. Retrieve completed bars only, from the selected provider, with availability no later than the replay clock.
2. Resolve facts to the appropriate available revision under the same policy.
3. Persist a snapshot containing sorted bar/fact IDs and a deterministic SHA-256 input hash.
4. Call the regular `run_scan` orchestrator with the immutable per-symbol bar snapshot and simulated clock.
5. Persist every decision step and link it to the snapshot and agent trace.

The normal live/research scan continues to use the same orchestrator and wall clock. Historical replay injects only its data snapshot and clock; it does not run a separate copy of the candidate or risk logic. Simulated timestamps are not written as actual ingestion/observation events.

Current agent implementations use point-in-time market bars for feature/strategy/risk evaluation. Fact IDs and counts are linked in the shared run trace and the immutable replay snapshot; fact payloads are not yet interpreted by current strategies. A dedicated news/macro interpretation agent is planned for 0.9.0. This release does not claim facts already alter strategy decisions.

## Provider isolation

Build 0.8.0 can copy Build 0.7 local tick-derived mid bars into the point-in-time archive without a network request. For these historical files, `source_available_at` is reconstructed as UTC bucket close plus a configurable delay (1 second by default). This is an explicit assumption, not recorded historical network arrival latency. The original Nexora `observed_at` is separately set to the actual local import time. Tick count is retained in its own field and is not represented as traded volume.

A replay is constrained to one source name. If multiple provider archives exist in the selected window, the request must specify the source. OTC spot Forex quotes are provider-specific; the system does not create a fictitious consolidated global price stream.

## Resource and validation limits

- PIT CSV upload: 20 MB maximum.
- A single import uses explicit open and close timestamps and validates every row before insertion.
- Replay: 1,000 evaluation points maximum per run; 2,000 bars per symbol snapshot; 500 facts per snapshot.
- Every request is timezone-aware. Naive timestamps are rejected.
- Future bars/facts and uncompleted candles are filtered by the replay clock, not by UI convention.

These bounds are intended for the current 8 GB local machine. Large windows should be split into smaller sessions.

## Historical tick pipeline

The Build 0.7 pipeline remains intact: authorized provider → raw daily tick archive → versioned normalizer → quote validation → Parquet → UTC bid/ask/mid/spread bars. Dukascopy S3 remains disabled by default. Provider identity and data provenance are preserved.

## Research and execution boundary

Build 0.8.0 records chronological strategy decisions only; it does not simulate fills or create orders. Existing EMA-trend and RSI-reversion baselines remain research-grade. No MT5 live data, feed failover, broker execution, ML/RL training or profitability claim is included. `LIVE_TRADING_ENABLED` stays hard-disabled.

## Build 0.9.0 — historical news and macro intelligence

Release: 0.9.0
Baseline: BalaBharath/Nexora main @ fd9d43a81e3ac7da8eb20e5451b9eab2638cdfce (Data Hub controls, Build 0.8.0)
Scope: Private local Forex research for EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD only.

### Delivered

- Provider-neutral ingestion boundary for news, macro observations and economic-calendar releases.
- GDELT DOC 2.0 recent-news adapter. It stores article title, URL, source domain, language, source-country metadata, GDELT first-seen time and deterministic currency relevance. It does not download or reproduce article full text.
- Bounded GDELT GKG 2.1 daily archive importer for older news metadata. It streams the tab-delimited daily ZIP, filters Forex-relevant items, retains the original ZIP in `.data/news/gdelt_gkg/raw`, and appends only selected article metadata and provenance into the PIT facts store.
- FRED/ALFRED series adapter using `output_type=3` (new and revised observations). A free FRED API key is required and is read only from `NEXORA_FRED_API_KEY` in the local `.env`. The `.env.example` template receives a blank placeholder only; the actual `.env` is never changed. The key is never returned to the dashboard or written to sync logs.
- FRED vintage date is stored as `source_available_at` at 23:59:59 UTC on the vintage date. Vintage dates are day-precision, not intraday release timestamps; the end-of-day mapping is deliberately conservative. This supports source-timestamp reconstruction, not exact minute-level public release replay.
- Generic timestamped economic-calendar CSV import for ECB, Bank of England, Bank of Japan, RBA, Bank of Canada, SNB, RBNZ and other sources. Forecast, actual, previous and units are separate payload fields. Later releases/revisions must be appended with the next revision number.
- Deterministic `news_macro_intelligence` agent trace. It routes facts to currencies and Forex pairs, assigns heuristic impact tiers, and classifies source provenance/timestamp assurance without inventing a numeric trust score. It never claims a bullish/bearish trade direction or calibrated probability.
- The historical replay passes only point-in-time visible facts into that agent at each replay instant. A normal current scan uses only facts that Nexora has actually ingested by that scan time. The summary is recorded in the agent trace and decision record. Existing EMA/RSI strategy and risk rules remain unchanged; this release does not use news/macro facts to generate a trade signal.
- Append-only sync-run audit table records provider, request window, counts and status without storing secrets.
- Data Hub controls for GDELT sync, FRED/ALFRED series import, timestamped calendar CSV import, provider status and recent fact inspection.

### Provider and timestamp rules

**GDELT DOC**
- DOC search is limited to approximately the latest three months and returns up to 250 article-list results per request.
- The Article List `seendate` is GDELT's first-seen timestamp. It is stored as `source_available_at`; it is not treated as verified publisher publication time or true event occurrence time.
- GDELT article facts have no `public_available_at` in this adapter. Therefore, do not use them in `PUBLIC_INFORMATION_REPLAY`; use `SOURCE_TIMESTAMP_RECONSTRUCTION` or `NEXORA_OBSERVED_REPLAY` according to the question being tested.
- Older GDELT history is available through the bounded GKG 2.1 CLI importer. It downloads only explicitly selected daily archives and does not mass-download the multi-terabyte historical corpus.

**GDELT GKG 2.1 historical archives**
- Run `scripts/import-gdelt-gkg.py` from the project root. A `--plan-only` option lists exact daily URLs without a network request.
- Hard caps: seven UTC dates per run, 50 MB compressed per day, 500 MB uncompressed per day, 250,000 rows scanned per day and 1,000 Forex-relevant facts stored per day. The importer reports any missing/truncated daily file; it never silently labels a truncated day complete.
- The GKG row's `V2.1DATE` is retained as the source-reported publisher publication timestamp and is used for `published_at` and `public_available_at` when non-zero. A zero/unknown `V2.1DATE` remains unavailable to strict public replay. The timestamp in `GKGRECORDID` is retained only as `gkg_batch_created_at` provenance; it is not treated as `source_available_at` or proof of Nexora observation. `event_time` uses the publication timestamp as a documented proxy when present; it is not the underlying real-world event occurrence time.
- GKG files are tab-delimited, headerless, one record per document. Only WEB collection rows with a URL and detected Forex currency relevance are stored. Metadata fields (themes, persons, organizations, locations, tone) are retained; full article text is not.
- Original compressed files are cached under `.data/news/gdelt_gkg/raw/` for reproducibility and rerun efficiency. This directory is runtime data and is not part of the overlay or Git.

**FRED / ALFRED**
- FRED series/observations requires a registered API key. Obtain it from the official FRED API page and place it in the local `.env` as `NEXORA_FRED_API_KEY=...`; never commit or paste the key into chat.
- Adapter queries observation vintages with `output_type=3`, so a revised value is appended as a new revision rather than replacing the earlier value.
- The ALFRED vintage date is a day-level source availability marker. Nexora maps it to 23:59:59 UTC for conservative source-time replay. It is not an exact release-time calendar.
- Macro observations are tagged with `observation_date`, `value`, units, frequency, series ID/title and vintage date. They are classified as actual/revised observations, not forecasts.
- One series request is capped at 10,000 vintage rows; narrow the date range if the limit is exceeded.

**Other official calendars**
- ECB and other central-bank data can be imported from timestamped CSV. This release intentionally does not infer publication times from observation dates or a provider's latest-updated timestamp.
- To qualify for public-information replay, the CSV must contain a verified `public_available_at`. `source_available_at` is suitable only for source-timestamp reconstruction. Missing timestamps stay UNKNOWN and are excluded by strict replay.

### Economic calendar CSV format

Required columns:
`event_key,event_name,currency,event_time,source_id,source_name`

Optional columns:
`published_at,public_available_at,source_available_at,forecast,actual,previous,unit,revision,source_revision`

All non-empty timestamps must be ISO-8601 with an explicit timezone. For one release event, use revision 1 for the forecast/scheduled record and append revision 2 (or the next integer) for the released actual or later revision. Never overwrite an earlier fact. Each file is limited to 5 MB and 5,000 rows.

### API

- `GET /api/intelligence/summary`
- `GET /api/intelligence/providers`
- `GET /api/intelligence/facts?limit=20`
- `POST /api/intelligence/news/gdelt/sync`
- Historical GKG import: `scripts/import-gdelt-gkg.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --plan-only` (drop `--plan-only` to execute the bounded download/import).
- `POST /api/intelligence/macro/fred/sync`
- `POST /api/intelligence/calendar/import-csv`

Provider network requests occur only after an explicit API/UI action. No provider polling is started at application startup. No new broker integration, MT5 link or real execution is enabled.

### Windows apply

From `D:\Project - S` after extracting the overlay:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\python.exe scripts\apply-build-0.9.0.py
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
cd apps\dashboard
npm install
npm run build
cd ..\..
```

Restart the backend and dashboard after the update. Existing `.data`, `.env`, raw BI5 archives, normalized Parquet, point-in-time bars/facts, legacy records and paper state are not included in the overlay and are not deleted by the updater. No new third-party Python dependency is required; `httpx` was already in the baseline requirements.

### Research limitations

- GDELT DOC article list is recent news discovery, not an exhaustive or guaranteed-complete global news archive. Its first-seen time is not publisher publication time.
- GDELT GKG is a rich structured metadata stream, not full article content. Currency relevance is inferred from extracted named entities/themes/locations, so it can miss articles or include false positives. A daily import can report missing/truncated days and should be reviewed before replay.
- FRED/ALFRED provides US-focused economic series; exact intraday publication times are not represented by the vintage date alone.
- FRED observations contain actual/revised values, not market consensus forecasts. Forecasts must come from a separate calendar provider/export.
- Currency relevance and impact tiers are keyword heuristics, not a validated NLP model, sentiment model or event-study result.
- The news/macro agent is context-only. It does not change trade decisions or risk gates in 0.9.0.
- No profitability claim, historical event coverage guarantee, public redistribution licence or live execution permission is made.
- Real order execution remains hard-disabled. Dukascopy S3 remains separately disabled pending terms/billing review.

### Next milestone

Build 1.0.0: selected live market-data provider / MT5 terminal adapter and feed-health controls, research and paper only. Keep strategy-model improvements after historical price/news/macro coverage and point-in-time replay can be evaluated on verified data.

## Build 0.9.0 — historical news and macro intelligence

Release: 0.9.0
Baseline: BalaBharath/Nexora main @ fd9d43a81e3ac7da8eb20e5451b9eab2638cdfce (Data Hub controls, Build 0.8.0)
Scope: Private local Forex research for EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD only.

### Delivered

- Provider-neutral ingestion boundary for news, macro observations and economic-calendar releases.
- GDELT DOC 2.0 recent-news adapter. It stores article title, URL, source domain, language, source-country metadata, GDELT first-seen time and deterministic currency relevance. It does not download or reproduce article full text.
- Bounded GDELT GKG 2.1 daily archive importer for older news metadata. It streams the tab-delimited daily ZIP, filters Forex-relevant items, retains the original ZIP in `.data/news/gdelt_gkg/raw`, and appends only selected article metadata and provenance into the PIT facts store.
- FRED/ALFRED series adapter using `output_type=3` (new and revised observations). A free FRED API key is required and is read only from `NEXORA_FRED_API_KEY` in the local `.env`. The `.env.example` template receives a blank placeholder only; the actual `.env` is never changed. The key is never returned to the dashboard or written to sync logs.
- FRED vintage date is stored as `source_available_at` at 23:59:59 UTC on the vintage date. Vintage dates are day-precision, not intraday release timestamps; the end-of-day mapping is deliberately conservative. This supports source-timestamp reconstruction, not exact minute-level public release replay.
- Generic timestamped economic-calendar CSV import for ECB, Bank of England, Bank of Japan, RBA, Bank of Canada, SNB, RBNZ and other sources. Forecast, actual, previous and units are separate payload fields. Later releases/revisions must be appended with the next revision number.
- Deterministic `news_macro_intelligence` agent trace. It routes facts to currencies and Forex pairs, assigns heuristic impact tiers, and classifies source provenance/timestamp assurance without inventing a numeric trust score. It never claims a bullish/bearish trade direction or calibrated probability.
- The historical replay passes only point-in-time visible facts into that agent at each replay instant. A normal current scan uses only facts that Nexora has actually ingested by that scan time. The summary is recorded in the agent trace and decision record. Existing EMA/RSI strategy and risk rules remain unchanged; this release does not use news/macro facts to generate a trade signal.
- Append-only sync-run audit table records provider, request window, counts and status without storing secrets.
- Data Hub controls for GDELT sync, FRED/ALFRED series import, timestamped calendar CSV import, provider status and recent fact inspection.

### Provider and timestamp rules

**GDELT DOC**
- DOC search is limited to approximately the latest three months and returns up to 250 article-list results per request.
- The Article List `seendate` is GDELT's first-seen timestamp. It is stored as `source_available_at`; it is not treated as verified publisher publication time or true event occurrence time.
- GDELT article facts have no `public_available_at` in this adapter. Therefore, do not use them in `PUBLIC_INFORMATION_REPLAY`; use `SOURCE_TIMESTAMP_RECONSTRUCTION` or `NEXORA_OBSERVED_REPLAY` according to the question being tested.
- Older GDELT history is available through the bounded GKG 2.1 CLI importer. It downloads only explicitly selected daily archives and does not mass-download the multi-terabyte historical corpus.

**GDELT GKG 2.1 historical archives**
- Run `scripts/import-gdelt-gkg.py` from the project root. A `--plan-only` option lists exact daily URLs without a network request.
- Hard caps: seven UTC dates per run, 50 MB compressed per day, 500 MB uncompressed per day, 250,000 rows scanned per day and 1,000 Forex-relevant facts stored per day. The importer reports any missing/truncated daily file; it never silently labels a truncated day complete.
- The GKG row's `V2.1DATE` is retained as the source-reported publisher publication timestamp and is used for `published_at` and `public_available_at` when non-zero. A zero/unknown `V2.1DATE` remains unavailable to strict public replay. The timestamp in `GKGRECORDID` is retained only as `gkg_batch_created_at` provenance; it is not treated as `source_available_at` or proof of Nexora observation. `event_time` uses the publication timestamp as a documented proxy when present; it is not the underlying real-world event occurrence time.
- GKG files are tab-delimited, headerless, one record per document. Only WEB collection rows with a URL and detected Forex currency relevance are stored. Metadata fields (themes, persons, organizations, locations, tone) are retained; full article text is not.
- Original compressed files are cached under `.data/news/gdelt_gkg/raw/` for reproducibility and rerun efficiency. This directory is runtime data and is not part of the overlay or Git.

**FRED / ALFRED**
- FRED series/observations requires a registered API key. Obtain it from the official FRED API page and place it in the local `.env` as `NEXORA_FRED_API_KEY=...`; never commit or paste the key into chat.
- Adapter queries observation vintages with `output_type=3`, so a revised value is appended as a new revision rather than replacing the earlier value.
- The ALFRED vintage date is a day-level source availability marker. Nexora maps it to 23:59:59 UTC for conservative source-time replay. It is not an exact release-time calendar.
- Macro observations are tagged with `observation_date`, `value`, units, frequency, series ID/title and vintage date. They are classified as actual/revised observations, not forecasts.
- One series request is capped at 10,000 vintage rows; narrow the date range if the limit is exceeded.

**Other official calendars**
- ECB and other central-bank data can be imported from timestamped CSV. This release intentionally does not infer publication times from observation dates or a provider's latest-updated timestamp.
- To qualify for public-information replay, the CSV must contain a verified `public_available_at`. `source_available_at` is suitable only for source-timestamp reconstruction. Missing timestamps stay UNKNOWN and are excluded by strict replay.

### Economic calendar CSV format

Required columns:
`event_key,event_name,currency,event_time,source_id,source_name`

Optional columns:
`published_at,public_available_at,source_available_at,forecast,actual,previous,unit,revision,source_revision`

All non-empty timestamps must be ISO-8601 with an explicit timezone. For one release event, use revision 1 for the forecast/scheduled record and append revision 2 (or the next integer) for the released actual or later revision. Never overwrite an earlier fact. Each file is limited to 5 MB and 5,000 rows.

### API

- `GET /api/intelligence/summary`
- `GET /api/intelligence/providers`
- `GET /api/intelligence/facts?limit=20`
- `POST /api/intelligence/news/gdelt/sync`
- Historical GKG import: `scripts/import-gdelt-gkg.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --plan-only` (drop `--plan-only` to execute the bounded download/import).
- `POST /api/intelligence/macro/fred/sync`
- `POST /api/intelligence/calendar/import-csv`

Provider network requests occur only after an explicit API/UI action. No provider polling is started at application startup. No new broker integration, MT5 link or real execution is enabled.

### Windows apply

From `D:\Project - S` after extracting the overlay:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\python.exe scripts\apply-build-0.9.0.py
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
cd apps\dashboard
npm install
npm run build
cd ..\..
```

Restart the backend and dashboard after the update. Existing `.data`, `.env`, raw BI5 archives, normalized Parquet, point-in-time bars/facts, legacy records and paper state are not included in the overlay and are not deleted by the updater. No new third-party Python dependency is required; `httpx` was already in the baseline requirements.

### Research limitations

- GDELT DOC article list is recent news discovery, not an exhaustive or guaranteed-complete global news archive. Its first-seen time is not publisher publication time.
- GDELT GKG is a rich structured metadata stream, not full article content. Currency relevance is inferred from extracted named entities/themes/locations, so it can miss articles or include false positives. A daily import can report missing/truncated days and should be reviewed before replay.
- FRED/ALFRED provides US-focused economic series; exact intraday publication times are not represented by the vintage date alone.
- FRED observations contain actual/revised values, not market consensus forecasts. Forecasts must come from a separate calendar provider/export.
- Currency relevance and impact tiers are keyword heuristics, not a validated NLP model, sentiment model or event-study result.
- The news/macro agent is context-only. It does not change trade decisions or risk gates in 0.9.0.
- No profitability claim, historical event coverage guarantee, public redistribution licence or live execution permission is made.
- Real order execution remains hard-disabled. Dukascopy S3 remains separately disabled pending terms/billing review.

### Next milestone

Build 1.0.0: selected live market-data provider / MT5 terminal adapter and feed-health controls, research and paper only. Keep strategy-model improvements after historical price/news/macro coverage and point-in-time replay can be evaluated on verified data.

## Build 0.9.0 — historical news and macro intelligence

Release: 0.9.0
Baseline: BalaBharath/Nexora main @ fd9d43a81e3ac7da8eb20e5451b9eab2638cdfce (Data Hub controls, Build 0.8.0)
Scope: Private local Forex research for EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD only.

### Delivered

- Provider-neutral ingestion boundary for news, macro observations and economic-calendar releases.
- GDELT DOC 2.0 recent-news adapter. It stores article title, URL, source domain, language, source-country metadata, GDELT first-seen time and deterministic currency relevance. It does not download or reproduce article full text.
- Bounded GDELT GKG 2.1 daily archive importer for older news metadata. It streams the tab-delimited daily ZIP, filters Forex-relevant items, retains the original ZIP in `.data/news/gdelt_gkg/raw`, and appends only selected article metadata and provenance into the PIT facts store.
- FRED/ALFRED series adapter using `output_type=3` (new and revised observations). A free FRED API key is required and is read only from `NEXORA_FRED_API_KEY` in the local `.env`. The `.env.example` template receives a blank placeholder only; the actual `.env` is never changed. The key is never returned to the dashboard or written to sync logs.
- FRED vintage date is stored as `source_available_at` at 23:59:59 UTC on the vintage date. Vintage dates are day-precision, not intraday release timestamps; the end-of-day mapping is deliberately conservative. This supports source-timestamp reconstruction, not exact minute-level public release replay.
- Generic timestamped economic-calendar CSV import for ECB, Bank of England, Bank of Japan, RBA, Bank of Canada, SNB, RBNZ and other sources. Forecast, actual, previous and units are separate payload fields. Later releases/revisions must be appended with the next revision number.
- Deterministic `news_macro_intelligence` agent trace. It routes facts to currencies and Forex pairs, assigns heuristic impact tiers, and classifies source provenance/timestamp assurance without inventing a numeric trust score. It never claims a bullish/bearish trade direction or calibrated probability.
- The historical replay passes only point-in-time visible facts into that agent at each replay instant. A normal current scan uses only facts that Nexora has actually ingested by that scan time. The summary is recorded in the agent trace and decision record. Existing EMA/RSI strategy and risk rules remain unchanged; this release does not use news/macro facts to generate a trade signal.
- Append-only sync-run audit table records provider, request window, counts and status without storing secrets.
- Data Hub controls for GDELT sync, FRED/ALFRED series import, timestamped calendar CSV import, provider status and recent fact inspection.

### Provider and timestamp rules

**GDELT DOC**
- DOC search is limited to approximately the latest three months and returns up to 250 article-list results per request.
- The Article List `seendate` is GDELT's first-seen timestamp. It is stored as `source_available_at`; it is not treated as verified publisher publication time or true event occurrence time.
- GDELT article facts have no `public_available_at` in this adapter. Therefore, do not use them in `PUBLIC_INFORMATION_REPLAY`; use `SOURCE_TIMESTAMP_RECONSTRUCTION` or `NEXORA_OBSERVED_REPLAY` according to the question being tested.
- Older GDELT history is available through the bounded GKG 2.1 CLI importer. It downloads only explicitly selected daily archives and does not mass-download the multi-terabyte historical corpus.

**GDELT GKG 2.1 historical archives**
- Run `scripts/import-gdelt-gkg.py` from the project root. A `--plan-only` option lists exact daily URLs without a network request.
- Hard caps: seven UTC dates per run, 50 MB compressed per day, 500 MB uncompressed per day, 250,000 rows scanned per day and 1,000 Forex-relevant facts stored per day. The importer reports any missing/truncated daily file; it never silently labels a truncated day complete.
- The GKG row's `V2.1DATE` is retained as the source-reported publisher publication timestamp and is used for `published_at` and `public_available_at` when non-zero. A zero/unknown `V2.1DATE` remains unavailable to strict public replay. The timestamp in `GKGRECORDID` is retained only as `gkg_batch_created_at` provenance; it is not treated as `source_available_at` or proof of Nexora observation. `event_time` uses the publication timestamp as a documented proxy when present; it is not the underlying real-world event occurrence time.
- GKG files are tab-delimited, headerless, one record per document. Only WEB collection rows with a URL and detected Forex currency relevance are stored. Metadata fields (themes, persons, organizations, locations, tone) are retained; full article text is not.
- Original compressed files are cached under `.data/news/gdelt_gkg/raw/` for reproducibility and rerun efficiency. This directory is runtime data and is not part of the overlay or Git.

**FRED / ALFRED**
- FRED series/observations requires a registered API key. Obtain it from the official FRED API page and place it in the local `.env` as `NEXORA_FRED_API_KEY=...`; never commit or paste the key into chat.
- Adapter queries observation vintages with `output_type=3`, so a revised value is appended as a new revision rather than replacing the earlier value.
- The ALFRED vintage date is a day-level source availability marker. Nexora maps it to 23:59:59 UTC for conservative source-time replay. It is not an exact release-time calendar.
- Macro observations are tagged with `observation_date`, `value`, units, frequency, series ID/title and vintage date. They are classified as actual/revised observations, not forecasts.
- One series request is capped at 10,000 vintage rows; narrow the date range if the limit is exceeded.

**Other official calendars**
- ECB and other central-bank data can be imported from timestamped CSV. This release intentionally does not infer publication times from observation dates or a provider's latest-updated timestamp.
- To qualify for public-information replay, the CSV must contain a verified `public_available_at`. `source_available_at` is suitable only for source-timestamp reconstruction. Missing timestamps stay UNKNOWN and are excluded by strict replay.

### Economic calendar CSV format

Required columns:
`event_key,event_name,currency,event_time,source_id,source_name`

Optional columns:
`published_at,public_available_at,source_available_at,forecast,actual,previous,unit,revision,source_revision`

All non-empty timestamps must be ISO-8601 with an explicit timezone. For one release event, use revision 1 for the forecast/scheduled record and append revision 2 (or the next integer) for the released actual or later revision. Never overwrite an earlier fact. Each file is limited to 5 MB and 5,000 rows.

### API

- `GET /api/intelligence/summary`
- `GET /api/intelligence/providers`
- `GET /api/intelligence/facts?limit=20`
- `POST /api/intelligence/news/gdelt/sync`
- Historical GKG import: `scripts/import-gdelt-gkg.py --start-date YYYY-MM-DD --end-date YYYY-MM-DD --plan-only` (drop `--plan-only` to execute the bounded download/import).
- `POST /api/intelligence/macro/fred/sync`
- `POST /api/intelligence/calendar/import-csv`

Provider network requests occur only after an explicit API/UI action. No provider polling is started at application startup. No new broker integration, MT5 link or real execution is enabled.

### Windows apply

From `D:\Project - S` after extracting the overlay:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\python.exe scripts\apply-build-0.9.0.py
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
cd apps\dashboard
npm install
npm run build
cd ..\..
```

Restart the backend and dashboard after the update. Existing `.data`, `.env`, raw BI5 archives, normalized Parquet, point-in-time bars/facts, legacy records and paper state are not included in the overlay and are not deleted by the updater. No new third-party Python dependency is required; `httpx` was already in the baseline requirements.

### Research limitations

- GDELT DOC article list is recent news discovery, not an exhaustive or guaranteed-complete global news archive. Its first-seen time is not publisher publication time.
- GDELT GKG is a rich structured metadata stream, not full article content. Currency relevance is inferred from extracted named entities/themes/locations, so it can miss articles or include false positives. A daily import can report missing/truncated days and should be reviewed before replay.
- FRED/ALFRED provides US-focused economic series; exact intraday publication times are not represented by the vintage date alone.
- FRED observations contain actual/revised values, not market consensus forecasts. Forecasts must come from a separate calendar provider/export.
- Currency relevance and impact tiers are keyword heuristics, not a validated NLP model, sentiment model or event-study result.
- The news/macro agent is context-only. It does not change trade decisions or risk gates in 0.9.0.
- No profitability claim, historical event coverage guarantee, public redistribution licence or live execution permission is made.
- Real order execution remains hard-disabled. Dukascopy S3 remains separately disabled pending terms/billing review.

### Next milestone

Build 1.0.0: selected live market-data provider / MT5 terminal adapter and feed-health controls, research and paper only. Keep strategy-model improvements after historical price/news/macro coverage and point-in-time replay can be evaluated on verified data.

NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE

## Build 1.0.0 — live quote boundary

The optional MT5 provider connects to the user's locally installed terminal and reads broker-specific latest bid/ask snapshots. The adapter is disabled by default, lazily imports its Windows-only dependency, and uses the terminal's current session without passing account credentials. Each snapshot preserves broker/provider identity, MT5 symbol mapping, source event time and Nexora observation time. Snapshots are append-only and do not receive a fabricated public-availability timestamp.

This is a manual snapshot bridge, not a continuous stream. It does not populate the PIT bar archive, build live candles, feed strategies or expose order functions. Historical Dukascopy S3 files remain a distinct historical source; provider quotes are never blended into a synthetic consolidated Forex tape. Real execution remains hard-disabled.

NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION

## Build 1.0.1 — MT5 timestamp normalization

The MT5 boundary retains the raw source timestamp (`source_event_ts_ms`) and the configured server UTC offset (`server_utc_offset_seconds`). Nexora derives `event_ts_ms` and `event_time` in UTC by subtracting the explicit server offset, then computes quote age from the corrected event timestamp. The offset is configuration, not automatic timezone discovery; verify it for every broker/server and revisit it when seasonal server time changes. Existing snapshot records are not rewritten.

NEXORA_BUILD_1_1_0_TO_1_3_0_LIVE_RESEARCH_STACK

## Builds 1.1.0–1.3.0 — live research layers

- Build 1.1.0: manually started/stopped, bounded MT5 quote-tick history polling; append-only raw/source and normalized timestamp retention; per-symbol watermarks, overlap deduplication, heartbeat and per-symbol errors.
- Build 1.2.0: completed UTC-aligned quote-derived OHLC bars at 1m, 5m, 15m and 1h; midpoint OHLC plus retained bid/ask OHLC; late-tick corrections are new revisions, not in-place changes.
- Build 1.3.0: explicitly parameterized simulated market fills using bid/ask, user-supplied slippage and commission, idempotency keys, paper positions and append-only fill events. P&L is in quote currency.
- The recorder does not auto-start. The terminal must be connected. `LIVE_TRADING_ENABLED` remains hard-disabled. The MT5 polling interface is not claimed to be a guaranteed lossless or exchange-grade streaming feed.

NEXORA_BUILDS_1_4_TO_1_8_LIVE_INTELLIGENCE_STACK

## Live quote research pipeline

The live research path is source-scoped: MT5 tick-history polling → append-only valid quote ticks → completed midpoint/bid/ask bars → read-only features → deterministic regime labels → strategy candidates → heuristic ranking. The research path has no order dependency and cannot create paper fills.

<!-- NEXORA_BUILDS_1_9_TO_2_2 -->
## Builds 1.9.0–2.2.0 data and validation flow

The data-operations service inspects only the local `.data` directory and SQLite manifests. It groups raw BI5 ticks, normalized Parquet, derived tick bars, raw GDELT archives, SQLite files and other data; estimates daily historical archive bytes only from completed local sample days; and emits a bounded weekday-aware acquisition plan. It makes no provider requests.

The batch PIT importer reuses completed local tick-derived bars and writes mid-price bars through the existing immutable point-in-time service. Provider identity and source-availability delay remain explicit. Quote-side research and walk-forward validation continue to use the provider-scoped tick-bar Parquet archive directly, with bid/ask-side fills and no synthetic OHLC fallback.
