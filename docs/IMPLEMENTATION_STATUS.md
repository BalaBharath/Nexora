# Nexora implementation status — Build 3.1.0

## Implemented foundations

- Seven-pair Forex registry and provider-neutral historical tick protocol.
- Dukascopy S3 daily BI5 adapter remains disabled by default and is gated by local settings/data-rights acknowledgement.
- Raw BI5 retention, checksum manifests, bounded normalisation and compressed Parquet.
- UTC tick-derived bid/ask/mid/spread bars for 1m, 5m, 15m, 1h, 4h and 1d.
- Quote-side tick-derived-bar research path from Build 0.7.0.
- Additive point-in-time facts and bars separate from legacy event/bar tables.
- Event time, publication time, public availability, explicit source availability, server-observed time and ingestion time are recorded separately.
- Append-only revisions with superseded-record references and content hashes.
- Three strict replay policies: public-information, Nexora-observed and source-timestamp reconstruction.
- Completed-bar and as-of availability filtering.
- Chronological historical replay calls the shared orchestrator and persists snapshot IDs/hashes, agent traces, replay steps and decisions.
- Provider source selection prevents unintentional OTC quote-stream blending.
- Data Hub point-in-time CSV import, local Build 0.7 tick-derived bar copy and replay controls.
- GitHub Actions backend tests and dashboard build remain enabled.

## Explicit limitations

- Existing legacy CSV bars and manually entered events are not backfilled with guessed availability metadata, so they are excluded from strict PIT replay until explicitly re-imported into the PIT archive with suitable timestamps.
- `SOURCE_TIMESTAMP_RECONSTRUCTION` is an assumption using supplied source timestamps; for local tick archive copy it means UTC bar close plus a configured delay, not recorded arrival latency or proof Nexora observed the feed then.
- `NEXORA_OBSERVED_REPLAY` uses server-assigned observation time; historical files imported now become visible only from the actual import time.
- The replay stores facts in its common temporal snapshot, but no news/macro interpretation agent or external news/calendar feed is implemented yet.
- Replay creates decisions/candidates, not executions. No simulated fills, partial fills, market impact, latency or broker reconciliation are modelled here.
- The currently executed strategies remain EMA trend and RSI reversion baselines; no advanced ML/RL training or automatic promotion is included.
- Replay is capped at 1,000 evaluation points, 2,000 bars per symbol, and 500 facts per snapshot.
- Dukascopy data rights, AWS Requester Pays billing and source-use permission require separate user review. No network download is initiated by this release.
- Build 1.0.0 adds an optional, disabled-by-default MT5 read-only latest-quote snapshot adapter. It is not a continuous tick feed, does not build live bars or change strategy inputs, and is not a global consolidated Forex quote. Live paper execution and real execution remain unimplemented/disabled.

## Verification boundary

Build 0.8.0 adds offline tests for append-only fact revisions, strict availability, candle-close gating, invalid CSV batch rejection and chronological shared-orchestrator replay. GitHub Actions runs backend tests and the Vite build on push/pull request. Offline tests do not validate any live provider, broker, profitability or source licensing claim.

## Build 0.9.0 news/macro capability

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

## Build 0.9.0 Fix 1

The shared orchestrator regression is repaired. Normal scans use current observed facts; historical replay uses only facts in its immutable snapshot. Regression tests cover both behaviours.

NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE

## Build 1.0.0 — read-only MT5 quote bridge

NEXORA BUILD 1.0.0 — READ-ONLY MT5 LIVE QUOTE BRIDGE
==================================================

Release scope
-------------
Build 1.0.0 adds an optional, disabled-by-default MetaTrader 5 (MT5)
terminal adapter for read-only bid/ask quote snapshots for the seven active
Forex pairs:
EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD.

The adapter uses the official MetaTrader5 Python package through the local
MT5 terminal. It initializes the terminal without passing account number,
password or server credentials, reads terminal metadata, selects symbols in
Market Watch and requests each symbol's latest tick. It never requests
account_info and contains no order_send, positions, order management or
trade-execution code.

What is implemented
-------------------
- Optional MT5 provider module with lazy import; offline CI does not need the
  MetaTrader5 package.
- Provider-specific symbol mapping to accommodate broker suffixes/prefixes.
- Explicit configuration and data-terms gates; both default to disabled.
- Read-only connect, snapshot, disconnect, status and snapshot-history APIs.
- Bid/ask validation, crossed-quote checks, non-finite numeric rejection,
  timestamp age and stale-quote classification.
- Append-only SQLite quote-snapshot records with source symbol, provider,
  broker label, event timestamp, Nexora observation timestamp and payload.
- Data Hub panel to connect, capture one snapshot and inspect the seven pairs.
- Tests using fake MT5/provider objects; tests do not connect to a broker.

What is not implemented
-----------------------
- No continuous streaming or background poller. A snapshot is an explicit
  user action and may miss price updates between snapshots.
- No full tick tape, raw tick archive, live OHLC bar builder or feed-to-PIT
  conversion in this build.
- The live snapshot table is not yet consumed by strategies/orchestrator.
- No broker credentials, API keys or account numbers are stored by Nexora.
- No real order route; LIVE_TRADING_ENABLED remains hard-coded false.
- MT5 data is the connected broker's own quote stream, not a consolidated
  global spot-Forex price or universal order book.
- Market-depth availability and meaning remain broker/symbol dependent.

Local setup
-----------
1. Review the connected broker/platform's data-use, storage and redistribution
   terms. Only enable this adapter after confirming that the intended local
   research use is permitted.
2. Install and open MetaTrader 5 on the Windows machine. Sign in manually.
   Use a demo account for the first connection test. Do not put a password or
   account number in Nexora's .env or dashboard.
3. From D:\Project - S, install the optional Windows package:
   .\.venv\Scripts\python.exe -m pip install -r requirements-mt5.txt
   The pinned 5.0.6231 release publishes a CPython 3.13 Windows x86-64 wheel,
   matching the Python 3.13 environment currently used in this project.
4. Add the following to the existing local .env (never commit .env):
   NEXORA_MT5_LIVE_DATA_ENABLED=true
   NEXORA_MT5_DATA_TERMS_CONFIRMED=true
5. If needed, set NEXORA_MT5_TERMINAL_PATH to the full path of terminal64.exe.
   The default adapter finds the installed terminal automatically.
6. For broker suffixes, edit the symbol map values in .env, for example:
   NEXORA_MT5_SYMBOL_EURUSD=EURUSD.a
   Leave the other mappings at the broker's exact Market Watch symbol names.
7. Restart the backend and open Data Hub. Connect MT5, then capture one quote
   snapshot. Check that timestamps are recent and quality is VALID for the
   supported symbols. A terminal connection alone does not prove all seven
   symbols are available.

Configuration reference
-----------------------
NEXORA_MT5_LIVE_DATA_ENABLED=false       # default; explicit opt-in required
NEXORA_MT5_DATA_TERMS_CONFIRMED=false   # default; explicit terms acknowledgement
NEXORA_MT5_TERMINAL_PATH=                # optional terminal64.exe path
NEXORA_MT5_MAX_QUOTE_AGE_SECONDS=60      # older quotes are labelled STALE
NEXORA_MT5_SYMBOL_EURUSD=EURUSD           # repeat for all seven active pairs

API
---
GET  /api/live-market/status
POST /api/live-market/connect
POST /api/live-market/snapshot
POST /api/live-market/disconnect
GET  /api/live-market/snapshots?symbol=EURUSD&limit=100

Validation boundary
-------------------
The automated tests use fixtures/fakes only. They validate the adapter
contract and local storage; they do not prove that a broker terminal is
installed, connected, licensed for use, or delivering real-time prices.
The user's Windows machine must complete the optional package installation
and manual terminal connection test.

No existing .data database, historical tick archive, PIT archive, news/macro
facts, paper ledger or .env file is included in or overwritten by the overlay.

NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION

## Build 1.0.1 — MT5 server timestamp correction

NEXORA BUILD 1.0.1 — MT5 BROKER TIMESTAMP CORRECTION
==================================================

Release purpose
---------------
Build 1.0.1 fixes the Build 1.0.0 MT5 quote adapter's assumption that the
raw MT5 tick timestamp is already UTC. The user's MetaQuotes-Demo terminal
reported tick timestamps consistently about 7,197 seconds ahead of the
Windows UTC clock during five checks on 2026-12-31. The observed difference
was approximately two hours.

This release adds an explicit, configurable broker-server UTC offset. It
preserves the raw MT5 timestamp and computes a separate corrected UTC event
timestamp for quote-age validation and dashboard display. For the observed
MetaQuotes-Demo feed, the local updater adds
NEXORA_MT5_SERVER_UTC_OFFSET_HOURS=2 to the user's local .env if the setting
does not already exist. An existing user value is never overwritten.

Timestamp semantics
-------------------
- source_event_ts_ms: original integer timestamp returned by MT5, unchanged.
  It is retained as the raw source timestamp representation and must not be
  labelled UTC without applying the configured offset.
- server_utc_offset_seconds: configured broker-server UTC offset in seconds.
- event_ts_ms: corrected UTC timestamp = source_event_ts_ms minus the
  configured server offset in milliseconds.
- event_time: ISO-8601 UTC form of event_ts_ms.
- age_seconds: Nexora UTC observation time minus corrected event_ts_ms.
- NEXORA_MT5_SERVER_UTC_OFFSET_HOURS: signed offset (including fractional
  offsets such as 5.5), accepted range -14 through +14. A server at UTC+2
  requires value 2; a source whose timestamps are already UTC requires 0.

The offset is explicit configuration, not automatic timezone discovery. The
user must review it when changing brokers/servers and when the broker changes
its server clock for seasonal time changes. Do not blindly assume all MT5
brokers use UTC+2. Check a fresh tick against a trusted UTC clock.

Database and compatibility
--------------------------
- The existing live_quote_snapshots table receives two additive columns:
  source_event_ts_ms and server_utc_offset_seconds.
- The migration uses PRAGMA table_info and ALTER TABLE only when a column is
  missing. Existing rows are not rewritten, deleted or reinterpreted.
- New snapshots retain both the original source timestamp and corrected UTC
  timestamp. The existing append-only update/delete triggers remain active.
- Old Build 1.0.0 snapshots keep their old FUTURE_TIMESTAMP classification;
  they are historical records and are intentionally not mutated. A new
  capture after applying this release produces corrected rows.
- API status/history responses expose the source timestamp and applied offset.

Scope and safety
----------------
- Read-only quotes only. No order_send, order, position, account-info or
  credential handling is introduced.
- LIVE_TRADING_ENABLED remains hard-coded false.
- Continuous tick recording, live candles, strategy consumption and live
  execution remain outside this release.
- Existing .data, SQLite data, historical archives, PIT facts/bars, news and
  macro facts, paper records and local .env are preserved.

Apply and validate
------------------
1. Extract the overlay ZIP into D:\Project - S and replace files when asked.
2. In PowerShell run:
   cd "D:\Project - S"
   .\.venv\Scripts\python.exe scripts\apply-build-1.0.1.py
3. Stop the running backend with Ctrl+C and restart it:
   .\scripts\run-backend.ps1
4. Keep MT5 open and signed in, then refresh Nexora in the browser. Reconnect
   MT5 and capture a new quote snapshot.
5. Confirm all seven pairs have reasonable positive ages and VALID quality.
   For the currently observed demo server, the expected correction is UTC+2.
6. Run regression tests and the dashboard production build:
   .\.venv\Scripts\python.exe -m pytest
   cd apps\dashboard
   npm run build
   cd ..\..

No complete local regression suite or user's broker recapture is claimed by
the package author. Those validations must be performed on the user's laptop.

NEXORA_BUILD_1_1_0_TO_1_3_0_LIVE_RESEARCH_STACK

## Builds 1.1.0–1.3.0 — live research layers

- Build 1.1.0: manually started/stopped, bounded MT5 quote-tick history polling; append-only raw/source and normalized timestamp retention; per-symbol watermarks, overlap deduplication, heartbeat and per-symbol errors.
- Build 1.2.0: completed UTC-aligned quote-derived OHLC bars at 1m, 5m, 15m and 1h; midpoint OHLC plus retained bid/ask OHLC; late-tick corrections are new revisions, not in-place changes.
- Build 1.3.0: explicitly parameterized simulated market fills using bid/ask, user-supplied slippage and commission, idempotency keys, paper positions and append-only fill events. P&L is in quote currency.
- The recorder does not auto-start. The terminal must be connected. `LIVE_TRADING_ENABLED` remains hard-disabled. The MT5 polling interface is not claimed to be a guaranteed lossless or exchange-grade streaming feed.

NEXORA_BUILDS_1_4_TO_1_8_LIVE_INTELLIGENCE_STACK

## Builds 1.4.0–1.8.0

Implemented: live-paper UI/adapter wiring, active-source paper readiness/guards, completed-bar feature calculations, rule-based regimes, three research-only strategies and cross-pair ranking. Still not implemented: automatic paper strategy execution, live broker order routing, calibrated ML probabilities, validated profitable strategies, guaranteed-lossless streaming, and full portfolio-level risk allocation.

<!-- NEXORA_BUILDS_1_9_TO_2_2 -->
## Builds 1.9.0–2.2.0 status

Implemented in the combined overlay: local storage and archive coverage reporting; sample-based Dukascopy dry-run acquisition plans; batch import of existing local tick-derived mid bars into PIT; provider-aware tick-bar backtest selection; deterministic 1x/2x/3x commission/slippage sensitivity runs; and expanding-window chronological train/validation/out-of-sample research diagnostics persisted in the existing research experiment table.

Not implemented: automatic provider downloads from the dashboard; article full-text crawling; event-by-event per-tick order simulation; order-book/queue, latency distribution, market impact, margin/financing/contract conversion; parameter optimization or machine-learning fitting; visual TradingView-style three-mode cockpit; real broker execution.

## Builds 2.3.0–2.4.0 status

Implemented: live-paper open-position concentration snapshot; preflight endpoint; atomic guard limiting concurrent live-paper positions to five and open positions per pair to one; dashboard portfolio-risk panel. Not implemented: currency-normalized exposure aggregation, stop-distance risk sizing, account-currency P&L conversion, leverage/margin, daily-loss or drawdown circuit breakers, historical-paper portfolio governor, autonomous strategy execution, or real execution.
NEXORA_BUILDS_2_3_TO_2_4

## Build 2.5.0 — live-paper position sizing

Implemented: active-source/fresh-quote position sizing for seven Forex majors; manually supplied USD account equity; 0.01–2.0% risk-per-trade input ceiling; USDJPY/USDCAD/USDCHF conversion for JPY/CAD/CHF quote currencies; pip-distance and estimated USD stop-loss reporting; existing concentration preflight; Live Paper UI quantity handoff.

Not implemented: stop-loss/take-profit persistence or monitoring, automatic exits, daily-loss or drawdown circuit breakers, combined currency exposure, margin/leverage, financing, broker lot-size rules, broker account-equity reads, historical-paper risk sizing, autonomous strategy execution or real broker execution.

NEXORA_BUILD_2_5_0_LIVE_PAPER_RISK_SIZING

## Builds 2.6.0–2.8.0

Implemented in this overlay: live-paper stop/target persistence and explicit protective checks; close-time USD conversion of realized paper P&L; optional daily realized-loss and realized drawdown entry circuit breakers; and fresh active-broker currency exposure reporting. Not implemented: background protective monitoring, guaranteed stop execution, unrealized-P&L circuit breakers, financing, margin, leverage, broker lot constraints, historical-paper risk controls, autonomous strategy execution or real broker execution.

NEXORA_BUILDS_2_6_TO_2_8

## Builds 2.9.0–3.1.0 — paper protection operations

Implemented: a user-triggered sweep for all ACTIVE protective levels; a single process-local, explicitly started/stopped monitor with 1–60 second bounded polling; explicit operator slippage/commission inputs; active-broker protection filtering; per-position results, sweep/error counters and last-run status; automatic stop when no ACTIVE protections remain; monitor shutdown on MT5 disconnect and API shutdown; dashboard controls and health status.

Not implemented: broker-side stop/target orders, guaranteed stop execution, guaranteed-lossless tick surveillance, monitor persistence across API restarts, multi-process coordination, real broker execution, or automatic strategy entry. Monitoring uses the latest recorded active-broker quote and the existing simulated paper close logic.

NEXORA_BUILDS_2_9_TO_3_1
NEXORA_BUILDS_2_9_TO_3_1

## Builds 3.2.0–3.4.0

Implemented: local quote-quality inspection for the seven configured pairs; append-only quote reliability audit history; offline contract/lot-step/margin estimates from manually supplied specifications and conversion assumptions; optional Historical Paper risk-aware replay with risk-budget sizing, stop-loss/take-profit checks, daily realized-loss entry blocks and realized drawdown entry blocks.

Not implemented: automatic monitor recovery/rearm after an error; automatic broker contract metadata discovery; broker account equity/free-margin reads; conversion of all historical pair P&L into a common USD portfolio; tick-level historical exits; intrabar path reconstruction; financing/swap, liquidity, market impact or actual broker execution. Historical risk mode is opt-in and one-position-per-symbol. Its subaccounts are abstract simulation-capital units.

## Build 3.5.0 — unified Trading Cockpit foundation

Implemented:
- A dedicated cockpit navigation page using the existing three-mode top-level switch.
- Lightweight, dependency-free SVG candlesticks with EMA20/EMA50 visual overlays and RSI14 context.
- Historical Paper chart reads from the same local OHLC archive used by the existing historical-paper runner.
- Live-Paper chart reads completed bars from the connected MT5 provider/broker only; disconnected state clears the live view rather than presenting old quotes as live.
- Explicit completed-bar build action from already-recorded ticks, plus a 15-second read-only refresh while Live-Paper is selected.
- Live intelligence candidates and paper positions/orders/fills shown read-only; open-position entry levels can be overlaid on the chart.
- Live-Real remains locked and uses only clearly labelled archived reference candles.

Not implemented in 3.5.0: real execution, order tickets, historical per-trade replay overlays, protective SL/TP chart lines, portfolio equity curve, multi-source selector or new provider/API services.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT

## Build 3.6.0 — opportunity monitor and multi-timeframe workstation

Implemented in the dashboard: seven-pair completed-1m overview cards; read-only candidate ordering from existing 1m live-intelligence output; 8-point leader hysteresis; click-through analysis / chart / quote-ledger layout; 1m, 5m, 15m, derived 30m and 1h charts; visible open-position entry, configured paper protection and recorded fill markers; manual multi-timeframe bar build. Live data remains provider/broker scoped.

Not implemented: autonomous agent execution, automated order routing, historical per-trade replay, persistent opportunity alerts/notifications, WebSockets, centralized FX depth, calibrated probability, equity curve or live-real execution. Candidate rule-strength is not win probability. The UI remains read-only.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION

## Build 3.7.0 — persistent opportunity lifecycle journal

Implemented in source:
- Append-only SQLite journal with immutable event rows for candidate detection, candidate no-longer-qualified transitions and pair data-state changes.
- Candidate records retain provider/broker identity, symbol, timeframe, strategy, direction, rank, rule strength, regime, bar-close time, reasons and selected feature/quote context.
- Repeated 15-second captures do not duplicate the same candidate for the same provider/broker/candidate ID.
- Candidate invalidation occurs only when that pair's current 1m state is READY; stale, warming-up and disconnected pairs do not erase a candidate from the journal.
- New API read/capture endpoints and a Trading Cockpit panel with explicit Start/Pause capture controls.

Capture is browser-driven while the cockpit is open; no background scheduler or autonomous strategy/order execution is introduced. User-machine test and UI validation are required before commit.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL

## Combined Builds 3.8.0–4.3.0

Implemented in this combined package:
- Deterministic, explainable specialist council for live-research candidates (data, regime, trend, momentum, spread; news abstains when no adapter is connected).
- Persistent global automation policy, explicitly enabled/armed single-process Live-Paper worker, source+candidate idempotency, risk preflight, capped sizing and local protective-level attachment. Existing protected positions are checked/re-armed with matching monitor assumptions before automation starts after an API restart.
- Per-trade historical replay, per-pair quote-currency equity/drawdown curves, next-bar-open entries, stop-first OHLC exits and stored replay runs from local OHLC archives. A read-only coverage endpoint checks each selected pair/date/timeframe before replay.
- Fail-closed worker status, append-only audit events and read-only paper-ledger/protection reconciliation.
- Persisted paper-forward normalized-return evidence with sample-size and active-day gates.

Important limits: no trained neural/LLM agents; no historical downloads; no consolidated Forex order book; no autonomous startup; worker/monitor coordination is one process only; historical prices may not be bid/ask executable prices; unlike quote currencies are not aggregated into USD; forward reports do not approve real trading. `LIVE_TRADING_ENABLED` remains false.

## Build 4.4.0 — Resumable historical data pipeline

- Added a no-network date-range planner and serial execution orchestrator that chunks arbitrary supported historical windows into at most 31-day provider/bar operations.
- Added optional explicit Dukascopy S3 acquisition using the existing Requester Pays/data-rights gates and a mandatory local-storage-risk acknowledgement on every download, with a hard stop if a complete sample estimate is at least 95% of free disk space.
- Added 30m to the stored UTC tick-derived timeframe registry (1m, 5m, 15m, 30m, 1h, 4h, 1d).
- Added optional PIT MID-OHLC preparation in chunks bounded by the existing 10,000-bar-per-pair limit.
- Per-run reports are persisted under `.data/pipeline_runs/`; raw and normalized archive manifests remain the durable daily checkpoints.
- The PIT import remains mid-price only with reconstructed source availability. End-to-end PIT quote-side Historical-Paper execution is still a follow-up; Live-Paper parity and live-readiness are not claimed.
- No new data API key is introduced. Dukascopy remains disabled by default; real execution remains hard-disabled.

## Build 4.5.0 — Historical data quality gate

- Added a local-only, read-only audit over daily raw BI5 and normalized tick Parquet manifests plus derived quote-side tick-bar Parquet.
- Verifies path containment, file existence, optional-by-flag SHA-256, raw-file size, Parquet schema/row counts, provider/symbol/date/version identity, tick validity counts, UTC timestamp bounds, bar alignment, OHLC consistency, spread validity and manifest checksum links.
- Reports weekend dates separately from missing weekday manifests; preserves distinct `NO_DATA`, `NO_TICKS`, `FAILED`, missing-manifest and corrupt-file states.
- Exposes `GET /api/data-ops/quality` and `scripts/audit-forex-data-quality.py`; checksum verification is on by default and one run is limited to 31 calendar days.
- The report's `READY` state is an archive-integrity result for the selected scope, not evidence of continuous market coverage, historical public availability, profitable performance or live readiness.
- No provider request, download, archive/database write, automated repair or broker execution is introduced. Real execution remains hard-disabled.
