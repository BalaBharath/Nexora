# Nexora Forex architecture — Build 0.8.0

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
