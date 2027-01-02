# Nexora — software work that must precede the final full-history laptop run

## Agreed execution order

The final operational step is to acquire the selected full historical dataset onto the laptop, run the complete system against it and inspect everything end to end. Do not turn the data download into the next software-development step or treat the existing data tooling as proof that the whole product is complete.

The sequence is:

1. Finish and verify the software capabilities using small deterministic fixtures and existing local samples.
2. Complete the acquisition/readiness software in Builds 5.14–5.18.
3. Implement and verify the remaining research, strategy, risk, automation and unified-workspace software milestones.
4. Review the exact provider terms, AWS cost exposure, chosen date range and measured disk headroom.
5. Only then download the full dataset to the laptop, build/verify all required archives and run the final integration and research validation.

## Known product requirements that are not made complete by Builds 5.14–5.18

The following items are a software backlog, not claims that the repository has no partial implementation. Re-read the relevant current code and tests before implementing each item; extend existing components instead of duplicating them.

### 1. Unified three-mode Trading Cockpit

The agreed product direction is one consistent TradingView-style workspace with separate data/execution backends for Live-Paper, Historical-Paper and a visibly locked Live-Real mode. The existing dashboard already has a Trading Cockpit and related panels, but the full product specification records further work such as synchronized chart interaction, deeper event navigation, consistent lifecycle overlays, and clear provenance for every marker. Live-Real must remain disabled; a visually shared workspace is not authority to place real orders.

### 2. Strategy research and agent hierarchy

The implemented strategy catalog still identifies EMA trend and RSI reversion as research baselines. The Strategy Council is deterministic and rule-based. The news/macro service supplies context and does not by itself establish a validated predictive strategy. Future software work must define versioned strategy contracts, specialist-agent evidence, disagreement/abstention reasons, a deterministic final decision coordinator, parameter/config hashes, experiment lineage and safe human-reviewed promotion. Do not describe a rules engine as trained AI/ML or claim a calibrated win probability without evidence.

### 3. Historical execution and experiment evidence

Existing backtest, tick-bar replay, paper trade ledger, cost-sensitivity and walk-forward components should be reviewed together. The final research stack must preserve point-in-time data availability, provider identity, quote-side bid/ask fills, commissions, spread and explicitly labelled slippage assumptions. It should record reproducible per-trade decisions and fills, train/validation/out-of-sample boundaries, experiment configuration and dataset hashes, and explain when history is insufficient. No future-bar leakage, silent missing-data substitution or cross-provider blending is acceptable.

### 4. Risk, automation and failure governance

Review the interaction among strategy approval, mode-aware position limits, sizing, currency concentration, margin assumptions, circuit breakers, protective levels, close/retry behaviour, reconciliation and global pause. Distinguish blocking new entries from managing existing positions. Current process-local workers and monitor limitations must stay explicit until a shared lease/coordination design is implemented and tested. A monitor must never be described as a broker-side stop.

### 5. Data operations and retention across every archive

Build 5.14–5.18 strengthens historical tick/bar readiness. Broader storage management still needs measured growth reporting for all local data classes: raw/normalized ticks, derived bars, live MT5 ticks and SQLite/WAL, GDELT raw archives/facts, FRED/calendar facts, PIT records, replay/backtest/paper ledgers, caches and temporary files. Retention, compaction and cleanup must be explicit, previewable, reversible where appropriate, and must never delete source-of-truth records or credentials accidentally.

### 6. Security and operational boundaries

The current application is intended for a single-user loopback/local setup and does not provide production authentication/authorization. Do not expose it to a LAN, public internet or cloud deployment until authentication, authorization, TLS, rate limiting, secret management, audit and operational controls are designed and implemented. Live-Real additionally needs separate legal, broker, exchange/product-permission, security, reconciliation and risk review; it remains hard-disabled in the current project stage.

## Completion gate before the bulk-data operation

Before downloading the full historical dataset:

- All agreed software modules and UI workflows have an explicit implementation status.
- Every required backend route and state transition has focused tests.
- Strategy-to-risk-to-paper lifecycle and failure/recovery paths are tested with deterministic fixtures.
- Research replay, walk-forward and cost-sensitivity paths have reproducible inputs and strict timestamp boundaries.
- The dashboard production build passes and the integrated workflows are reviewed locally.
- Full backend tests and GitHub Actions CI pass for the approved source commit.
- The 5.14–5.18 range planner and archive audit have been run against any existing sample data.
- Provider-use rights, AWS Requester Pays costs, data range and storage headroom are reviewed before any actual download.

After that gate, the full acquisition should run in bounded chunks on the laptop, with pipeline reports and a full-range checksum/coverage audit. Research validation follows only against the archive that actually passed the selected integrity and coverage criteria.
