# Nexora — Private Forex Research Platform

**Release:** Build 0.8.0 — Point-in-Time Intelligence & Historical Multi-Agent Replay  
**Scope:** One private user; EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD.  
**Execution:** Research and historical decision replay only. Live broker feeds and real execution remain disabled.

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
