# Nexora — Private Forex Research Platform

**Release:** Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal
**Scope:** One private user; EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD.
**Execution:** Research, paper and optional read-only broker quote snapshots; real order execution remains hard-disabled.

## Nexora Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal

This release strengthens the existing bid/ask Historical-Paper algorithm replay. Every simulated ENTRY/EXIT and every skipped execution is persisted in an append-only journal linked to its strategy decision, point-in-time snapshot hash and shared paper-ledger IDs. All selected symbols and strategies in one replay now share one isolated Historical-Paper portfolio key, so the existing position-count and per-pair limits apply to the entire run rather than separate symbol/strategy sub-books.

- **5.19:** One run-wide Historical-Paper risk book across selected pairs and strategies.
- **5.20:** Append-only, decision-linked ENTRY/EXIT/SKIPPED execution journal with quote time, fill model and paper-ledger identifiers.
- **5.21:** Replay detail API and Algorithm Engine UI inspection of current and previously saved execution journals.

The release does not add strategies, claim a profitability edge, start data downloads, alter the live quote adapter or add a broker order path. Existing bar-level stop/target assumptions and paper-fill limitations remain. The full Trading Cockpit integration is a later milestone.

## Nexora Builds 5.14–5.18 — Historical Archive Readiness Software

This release adds a strict read-only planner for full-range acquisition sizing, a sample-based storage estimate that includes selected timeframe Parquet, and a sequential long-range integrity audit built from the existing 31-day quality checker. It does not download market data. The final full-history acquisition and laptop run remain a later, explicitly approved operational step after the remaining product software is completed.

- **5.14:** Long-range, bounded acquisition and coverage plan.
- **5.15:** Measured storage estimates from existing raw, normalized tick and per-timeframe bar files; unknown samples remain unknown.
- **5.16:** Sequential read-only quality audit across long date ranges.
- **5.17:** Seven-pair/timeframe coverage matrix with visible missing/no-data/failed sessions.
- **5.18:** Research-readiness result and an operator CLI/API plan. Planning and auditing never download provider data.

The full product software is not declared complete by this data-readiness release. See `docs/SOFTWARE_COMPLETION_BEFORE_FINAL_DATA.md` for the remaining software sequence before the final bulk-data download and end-to-end laptop run.

## Nexora Builds 5.11–5.13 — Combined System Verification

This combined release verifies the existing strategy-to-paper lifecycle, failure handling and ledger safety. Strategy evaluation remains decision-only; risk review is separate; all fills remain simulated. It adds milestone-labelled integration tests and a source-manifest audit without adding a provider, downloading historical data, changing the trading database schema or enabling real execution.

- **5.11:** End-to-end strategy decision, separate portfolio risk review, Historical-Paper order, fill, protection, close/P&L and reconciliation.
- **5.12:** Fail-closed regressions for a disconnected Live-Paper quote source, mismatched Historical-Paper provenance, pre-decision quotes, overfills and fills after cancellation.
- **5.13:** Release/API safety contract, immutable-ledger reconciliation verification and manifest hash audit.

The three milestones are delivered in one overlay. Complete the focused tests, release audit, full backend suite and dashboard build locally before approving a single GitHub release. Historical-data acquisition/storage remains the next separate phase after this engineering verification.


## Build 0.8.0

Build 0.8.0 adds a separate temporal archive and replay runner:

- Append-only point-in-time facts with event, publication, public-availability, source-availability, observed and ingestion timestamps.
- Append-only point-in-time OHLC bars with explicit bar-open and bar-close times, provider identity and revisions.
- Three distinct replay policies: public-information, Nexora-observed and source-timestamp reconstruction.
- Strict as-of snapshots: a bar must be complete and available by the simulated time; a fact must have a policy-valid availability timestamp no later than that time.
- Corrections are new revisions. A replay at an earlier time sees only the revision that was available then.
- Provider archives are not blended. A replay must select a source when more than one source exists in its selected window.
- Historical replay advances chronologically and invokes the same orchestrator, feature, strategy, risk and opportunity-competition path used by a normal scan.
- Agent-run traces, immutable snapshot IDs and hashes, replay steps, decisions and source IDs are persisted for audit.
- Backend regression tests cover revision timing, unverified timestamp exclusion, candle-close gating, invalid CSV validation and shared-orchestrator replay.

### Timestamp meanings and replay policies

| Timestamp | Meaning |
|---|---|
| `event_time` | When an event happened or applies. It does not prove the information was known then. |
| `published_at` | Source's stated publication timestamp. |
| `public_available_at` | Operator-declared public availability used by `PUBLIC_INFORMATION_REPLAY`; source verification remains a data-quality responsibility. |
| `source_available_at` | Explicit provider/source timestamp used by `SOURCE_TIMESTAMP_RECONSTRUCTION`. It is a reconstructed assumption, not evidence Nexora observed the data then. |
| `observed_at` | Server timestamp when Nexora actually received/stored the fact or bar. Used by `NEXORA_OBSERVED_REPLAY`. |
| `ingested_at` | Persistence timestamp, separately retained for audit. |

Strict policy behaviour:

- `PUBLIC_INFORMATION_REPLAY` includes only records with `public_available_at` and a `PUBLIC_TIMESTAMP_DECLARED` status.
- `NEXORA_OBSERVED_REPLAY` uses server-assigned `observed_at`. Importing old data today does not make it visible to a replay from last year.
- `SOURCE_TIMESTAMP_RECONSTRUCTION` uses only the explicit `source_available_at` supplied with the source export. It must not be silently derived from the bar's open time.
- Records with missing policy timestamps are excluded. Existing Build 0.7 CSV bars and manual events are not retroactively assigned availability timestamps and remain outside strict replay.

## Point-in-time bar CSV

Use the separate Data Hub import labelled **Point-in-time replay**. Required columns:

```csv
timestamp,bar_close_time,open,high,low,close
2025-01-01T00:00:00Z,2025-01-01T01:00:00Z,1.1000,1.1010,1.0990,1.1005
```

For source-timestamp reconstruction, add `source_available_at`; for public-information replay, add `public_available_at`. `volume`, `tick_count` and `revision` are optional. Availability timestamps must not precede `bar_close_time`. CSV imports must be timezone-aware ISO-8601. The importer rejects invalid rows before writing the batch. `observed_at` is assigned by Nexora during import.

The Data Hub also supports copying existing Build 0.7 tick-derived mid bars from the local `.data/tick_bars/` archive. It does not call S3 or the network. For this import, `source_available_at` is reconstructed as the UTC bucket close plus a configurable delay (default 1 second). This is an assumption, not recorded historical network latency. `observed_at` is the actual current import time. Tick count is retained separately and is not represented as traded volume.

A provider can provide multiple independent quote streams. Preserve its real source name and ID; do not combine feeds merely because they quote the same pair.

## API

- `GET /api/point-in-time/summary`
- `POST /api/point-in-time/facts`
- `GET /api/point-in-time/facts?as_of=...&policy=...`
- `POST /api/point-in-time/bars/import-csv?symbol=EURUSD&timeframe=1h&source_id=...&source_name=...`
- `POST /api/point-in-time/bars/import-tick-archive?symbol=EURUSD&timeframe=1m&start_date=2025-01-01&end_date=2025-01-03&provider_id=dukascopy_s3&source_delay_seconds=1`
- `GET /api/point-in-time/bars?symbol=EURUSD&timeframe=1h&as_of=...&policy=...&source_name=...`
- `POST /api/replay/run`
- `GET /api/replay/sessions`
- `GET /api/replay/sessions/{session_id}`
- `GET /api/replay/sessions/{session_id}/steps`

Example replay request:

```json
{
  "symbols": ["EURUSD"],
  "timeframe": "1h",
  "start_at": "2025-01-01T01:00:00Z",
  "end_at": "2025-01-03T00:00:00Z",
  "availability_policy": "SOURCE_TIMESTAMP_RECONSTRUCTION",
  "source_name": "provider_export",
  "estimated_cost_bps": 4,
  "max_steps": 1000
}
```

`max_steps` is capped at 1,000 per request to bound local CPU, memory and SQLite writes on the current 8 GB machine. Narrow the date range or use a higher timeframe for larger archives.

## Windows update

From `D:\Project - S`:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\python.exe scripts\apply-build-0.8.0.py
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
cd apps\dashboard
npm install
npm run build
cd ..\..
```

The overlay excludes `.data`, `.env`, `.venv`, `node_modules`, caches and user-specific files. The additive schema creates new point-in-time and replay tables only. Existing tick archives, imported bars, events, paper positions and credentials are not deleted or rewritten.

## What this release does not do

- It does not enable MT5, a broker live feed, live paper execution or real orders.
- It does not simulate execution fills or use future quotes to fill replay decisions. This release is a chronological decision replay, not a fill simulator.
- Current strategy evaluation is still the existing EMA-trend and RSI-reversion baseline. It is not an advanced ML/RL model.
- Fact IDs and counts are linked to the shared run trace, but current strategies do not interpret fact payloads. A news/macro interpretation agent and external news/economic-calendar connectors are a later milestone.
- It does not claim historical public availability when a source timestamp is absent or unverified.
- No profitability, broker execution or market-data-rights claim is made.

## Roadmap

- **0.8.0:** Point-in-time temporal store and chronological shared-orchestrator replay.
- **0.9.0:** Historical news/macro connectors, source-quality/relevance agents and event revision ingestion.
- **1.0.0:** Selected provider/MT5 live market-data adapter and feed-health monitoring (research/paper only).
- **1.1.0:** Advanced strategy/model laboratory with chronological walk-forward validation.
- **1.2.0:** Validated autonomous paper execution with broker-specific quote-side fill assumptions.

`LIVE_TRADING_ENABLED` remains hard-disabled.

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

## Build 1.0.0 — optional MT5 quote snapshots

Nexora now includes an optional, disabled-by-default, read-only MetaTrader 5 terminal bridge for explicit latest bid/ask snapshots. Install it only on Windows with `requirements-mt5.txt` after reviewing your provider's terms. It stores append-only broker-attributed snapshots; it is not a continuous tick recorder, strategy feed or order-execution connection. See `docs/BUILD_1.0.0_HANDOFF.txt`.

NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION

## Build 1.0.1 — MT5 server timestamp correction

The read-only MT5 adapter now preserves the raw MT5 timestamp and applies the explicitly configured `NEXORA_MT5_SERVER_UTC_OFFSET_HOURS` before calculating UTC event time and quote age. The setting is broker/server-specific; it is not a universal MT5 default. Existing snapshots are preserved. See `docs/BUILD_1.0.1_HANDOFF.txt`.

NEXORA_BUILD_1_1_0_TO_1_3_0_LIVE_RESEARCH_STACK

## Builds 1.1.0–1.3.0 — live research stack

Nexora adds manually controlled MT5 tick-history polling, completed UTC quote-derived
bars, and explicit-parameter simulated paper fills. The recorder is off until started
from Data Hub. No broker orders are sent; `LIVE_TRADING_ENABLED` remains hard-disabled.
See `docs/BUILD_1.1.0_HANDOFF.txt`, `docs/BUILD_1.2.0_HANDOFF.txt`,
`docs/BUILD_1.3.0_HANDOFF.txt` and `docs/BUILD_1.1_TO_1.3.0_INVENTORY.txt`.

NEXORA_BUILDS_1_4_TO_1_8_LIVE_INTELLIGENCE_STACK

Nexora Builds 1.4.0–1.8.0 repair the Live · Paper dashboard workflow, connect the paper simulator to the active MT5 broker source with an explicit fresh-quote readiness check, and add read-only live features, regime heuristics, multi-strategy research candidates and transparent candidate ranking. Strategy candidates are not orders and do not automatically control paper positions. See `docs/BUILD_1.4_TO_1.8.0_INVENTORY.txt`.

<!-- NEXORA_BUILDS_1_9_TO_2_2 -->
## Current release: Builds 1.9.0–2.2.0

This combined release adds local historical archive accounting and dry-run acquisition planning, bounded local tick-bar imports into the point-in-time archive, provider-aware quote-side cost sensitivity, and chronological expanding-window validation. Historical provider downloads remain manual, require the existing data-rights and Requester Pays acknowledgements, and are never triggered by dashboard refreshes. See `README-BUILDS-1.9-2.2-APPLY.txt`.

## Builds 2.3.0–2.4.0 — Portfolio concentration governance

Adds a read-only view of open live-paper positions, a paper-entry preflight endpoint, and an atomic concentration guard in the existing live-paper entry transaction. The initial policy permits at most five concurrent live-paper positions and one open position per Forex pair. It is deliberately not represented as a complete account-risk, margin or currency-conversion model. See `README-BUILDS-2.3-2.4-APPLY.txt`.
NEXORA_BUILDS_2_3_TO_2_4

## Build 2.5.0 — Live-quote paper position sizing

Adds `POST /api/risk/size` and a Live Paper calculator. The calculator uses the active MT5 broker's fresh quote, manually entered USD paper equity, a stop-price reference and a risk percentage capped at 2%. JPY/CAD/CHF quote-currency risk is converted with the same broker's fresh USD cross quote. It returns whole base-currency units and checks the existing portfolio concentration policy before copying the quantity into the paper form. It never submits an order. The stop price is not attached to a position or monitored. See `docs/BUILD_2.5.0_HANDOFF.txt`.

NEXORA_BUILD_2_5_0_LIVE_PAPER_RISK_SIZING

## Builds 2.6.0–2.8.0 — Live-paper risk controls

- Build 2.6.0 adds persistent stop-loss/take-profit levels for open live-paper positions and an explicit user-triggered check/close action using the existing quote-side paper-close path.
- Build 2.7.0 adds optional operator-configured daily realized-loss and realized drawdown circuit breakers. New entries are blocked when an enabled limit is reached or a close cannot be converted into USD.
- Build 2.8.0 adds a read-only currency exposure view using fresh active-broker midpoint marks and USD currency conversions.

These controls apply only to the live-paper ledger. Protective checks are user-triggered, not background monitored. Circuit breakers count realized closes only, not unrealized P&L, financing or margin. No real broker order route is added.

NEXORA_BUILDS_2_6_TO_2_8

## Builds 2.9.0–3.1.0 — Managed paper protection monitoring

Build 2.9.0 adds an explicit batch sweep across all open positions with ACTIVE protective levels. Build 3.0.0 adds a single process-local monitor which can be started and stopped explicitly by the operator, with a bounded 1–60 second interval and explicit slippage/commission assumptions. Build 3.1.0 adds monitor health, counters and safe lifecycle handling: one worker per API process, no automatic startup, stop on MT5 disconnect and API shutdown, and a dashboard status/control panel.

The monitor uses the latest recorded MT5 quotes and the existing simulated paper close path. It is not a broker-side stop, guaranteed fill, guaranteed-lossless tick watcher or real order route. A backend restart stops it; the operator must explicitly arm it again. MT5 and the tick recorder must provide fresh quotes. See `README-BUILDS-2.9-3.1-APPLY.txt`.
NEXORA_BUILDS_2_9_TO_3_1

## Builds 3.2.0–3.4.0 — risk reliability, margin estimates and historical-paper controls

Build 3.2.0 adds local active-broker quote-quality inspection for all seven configured Forex pairs and append-only reliability audit snapshots. It does not connect MT5 or operate the tick recorder. Separately, the protection monitor pauses to PAUSED_ERROR after any failed sweep/worker exception and requires manual review/rearm. Build 3.3.0 adds an offline contract/lot/margin estimator based only on operator-entered broker specifications and conversion assumptions; it does not read broker account data. Build 3.4.0 adds opt-in stop-loss/take-profit replay, risk-budget sizing, daily realized-loss entry blocks and realized drawdown entry blocks to Historical Paper. All services are local and use existing free dependencies; there are no paid APIs, cloud services or data downloads.

Historical risk outputs are abstract simulation-capital units (not broker currency or quote-currency P&L), not a consolidated USD portfolio. Stop/target checks use OHLC bars; if both levels occur in the same candle, stop-loss is assumed first. The outputs are research diagnostics, not broker-accurate fills or evidence of profitability. Real order execution remains hard-disabled.

## Build 3.5.0 — unified trading cockpit foundation

Adds a dedicated, read-only Trading Cockpit page shared by the existing Live-Real, Live-Paper and Historical-Paper mode selector. It renders a lightweight SVG candlestick chart with EMA20/EMA50 overlays, basic RSI context, active live-paper entry markers, mode-specific data provenance, live research-only candidates, and a read-only positions/orders/fills view.

Live-Paper candles and ledger rows are filtered to the currently connected MT5 provider/broker identity; no broker streams are blended. The operator can explicitly build completed OHLC bars from already-recorded ticks. Historical Paper and Live-Real reference views read the existing local OHLC archive; Live-Real is visibly locked and the chart is labelled archive-only. No new API service, market download, third-party package or real order route is introduced.

This is the cockpit foundation, not a complete execution terminal: the chart does not yet render historical trade-by-trade fills, persistent protective-level overlays, an equity curve, or editable order tickets. Existing Live Paper controls remain in their existing workspace. `LIVE_TRADING_ENABLED` remains hard-disabled.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT

## Build 3.6.0 — seven-pair opportunity monitor and multi-timeframe workstation

Adds a seven-pair 1m monitor and a click-through selected-pair workstation. Candidate cards use the existing deterministic live-research `signal_strength`, displayed as rule strength rather than win probability. The current leader is kept unless it disappears or another candidate leads by at least eight strength points. The detailed workspace contains analysis/reasoning on the left, five timeframe panes in the center, and broker quote / paper order / fill context on the right.

The 1m, 5m, 15m and 1h charts reuse existing APIs. The 30m chart is derived from exactly six consecutive complete 5m candles; missing intervals are not filled. Existing open paper position entry levels, saved protection levels and recorded paper fill markers are drawn when they fall within the visible chart range. Live-Paper records are filtered to the active provider and broker. Historical and Live-Real views use only local archive candles, with Live-Real still locked.

This is a read-only monitor/workstation. It does not run autonomous agents, approve trades, submit or close paper orders, connect a real account, persist disappearing opportunity alerts, provide global Forex market depth, or create historical per-trade replay/equity curves. `LIVE_TRADING_ENABLED` remains false.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION

## Build 3.7.0 — persistent opportunity and data-state journal

Adds an explicit, append-only research journal for live 1m opportunity snapshots. While the operator enables capture in the Trading Cockpit, the browser requests a read-only snapshot every 15 seconds. The API persists a candidate once per provider/broker/candidate ID, records when a candidate is no longer present after its pair has a READY snapshot, and records data-state transitions. A stale or disconnected pair does not falsely invalidate an earlier candidate.

The journal is observational and does not start the MT5 recorder, run a background worker, create/modify/close paper orders, read broker account information, or enable real execution. Capture pauses when disabled or when the cockpit page is closed. Events are stored locally in SQLite with append-only update/delete protection. No paid APIs, cloud services, external market downloads or new dependencies are added.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL

## Combined Builds 3.8.0–4.3.0 — strategy council, paper automation and validation

This combined release adds a deterministic specialist-rule council with inspectable votes; persistent global paper automation controls; detailed per-trade historical replay over already stored local OHLC bars; an explicitly armed single-process Live-Paper worker using existing quote-side simulated fills and local protection records; fail-closed worker/recovery checks; and a persistent paper-forward evidence report. Historical P&L remains per-pair quote-currency units. The forward assessment is an equal-weight normalized diagnostic, not account equity or a live-readiness certificate.

Automated paper entries are OFF by default and require the existing realized daily-loss/drawdown circuit breaker to be configured/enabled. The worker is process-local and never restores on startup. Real broker account reads and real order routes remain absent; `LIVE_TRADING_ENABLED` remains hard-disabled. Historical replay uses bars already present in `.data`; this release does not download history or use synthetic demo data as evidence.

## Build 4.4.0 — Resumable historical data pipeline

The historical data pipeline can plan or execute multi-month/year date ranges in bounded chunks. Plan-only is the default and makes no network requests. Actual Dukascopy S3 downloads require `--execute --download`, both existing local `.env` gates, `--acknowledge-requester-pays`, `--confirm-data-rights`, and storage-risk acknowledgement on every download. See `docs/BUILD_4.4.0_DATA_PIPELINE.md`.

Stored UTC tick-derived timeframes now include 1m, 5m, 15m, 30m, 1h, 4h and 1d. The optional PIT import is mid-OHLC only; this build does not claim end-to-end PIT quote-side Historical-Paper trade execution. Real broker execution remains hard-disabled.

## Build 4.5.0 — Historical data quality gate

Build 4.5.0 adds a read-only audit of local raw BI5, normalized tick Parquet and derived bid/ask/mid/spread bars. It checks manifests, checksums, file containment, Parquet schema/counts, timestamps, UTC buckets and quote OHLC consistency. Weekend, missing weekday, `NO_DATA`, `NO_TICKS`, `FAILED` and corrupt-file states remain distinct. Run `scripts/audit-forex-data-quality.py` or call `GET /api/data-ops/quality`. Checksums are verified by default; one audit covers up to 31 calendar days. The audit does not download, repair or write archive data. `READY` is not a trading-performance or live-readiness claim.


## Builds 4.9.0–5.1.0 — Research foundation

Adds a local provider-readiness inventory, strict quote/source provenance contract, five-year chronological development/out-of-sample planner (2 years + year 3 onward), and read-only multi-timeframe opportunity confluence. No data is downloaded and no orders are created. See `docs/BUILD_4.9_TO_5.1_RESEARCH_FOUNDATION.md`.

<!-- NEXORA_BUILDS_5_5_TO_5_7 -->

## Builds 5.5.0–5.7.0 — unified Live-Paper risk

See `docs/BUILDS_5.5_TO_5.7_PORTFOLIO_RISK.md` and `docs/DEVELOPMENT_WORKFLOW.md`.

## Nexora Build 5.8.0

Order-lifecycle reliability: serialized paper-order state transitions, strict fill idempotency, reserved exit quantities, safe cancel retries, and replayable close requests. Live broker execution remains disabled.

## Nexora Build 5.9.0

Paper-engine recovery diagnostics: a full-ledger consistency scan, separate pending-order/open-position status, and append-only reconciliation reports. The original trade ledger is never automatically repaired or rewritten.

## Nexora Build 5.10.0

Mode-aware paper risk governance: Live-Paper keeps its account-wide concentration and realized-risk gates; Historical-Paper gains equivalent position-slot checks isolated to each portfolio book. The two modes remain separate and real broker execution remains disabled.
