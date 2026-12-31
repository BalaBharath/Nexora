# Nexora implementation status — Build 0.8.0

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
- Live MT5 feed, external news/economic calendar connectors, live paper feed and real execution remain unimplemented.

## Verification boundary

Build 0.8.0 adds offline tests for append-only fact revisions, strict availability, candle-close gating, invalid CSV batch rejection and chronological shared-orchestrator replay. GitHub Actions runs backend tests and the Vite build on push/pull request. Offline tests do not validate any live provider, broker, profitability or source licensing claim.
