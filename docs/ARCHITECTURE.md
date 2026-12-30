# Architecture map

## Runtime shape

The initial system is a modular monolith: one FastAPI Python process, SQLite in WAL mode, local files under `.data/`, and a separately served React dashboard. Internal services have explicit interfaces but are not separate OS processes. This avoids unnecessary RAM and network complexity on the current 8 GB laptop.

## Decision pipeline

`Market data import → validation → immutable OHLC rows → feature summary → baseline strategy candidates → eligibility/cost gate → deterministic risk veto → ranked candidate board → manual paper order → simulated fill → position/event archive`.

The current scan records per-symbol observations even where no bars or no signal exist. The orchestrator writes a run trace, all candidate outcomes and a final `NO_TRADE` or `CANDIDATES_AVAILABLE` decision. It never places an order as part of a scan.

## Memory and recovery

SQLite tables store bars, events, agent runs, opportunities, decisions, paper orders/positions, backtests, research experiments/models, stream watermarks and checkpoints. The event store deduplicates by stable hash when a caller does not supply a key. Timestamps are stored in UTC ISO-8601 format with event-time and observed-time distinction. Restart uses the persistent `.data/quant_local.sqlite3` database. Replay only returns archived events; it does not pretend that absent provider data has been reconstructed. Provider gap-fill and complete stream replay are not yet implemented.

## Research vs execution boundary

The research registry only records hypothesis and model metadata. It does not mutate strategy code or activate models. `LIVE_TRADING_ENABLED` is hardcoded false in this release and there is no live order endpoint. The paper broker accepts only eligible candidates already recorded by the scan and creates simulated fills.

## Planned hierarchy

A catalogue lists specialist departments and their child modules for observability. Status is one of `IMPLEMENTED`, `PARTIAL`, `RESEARCH_ONLY`, `NOT_IMPLEMENTED` or `DISABLED`. An entry in the catalogue is not proof of a separately running autonomous AI agent.
