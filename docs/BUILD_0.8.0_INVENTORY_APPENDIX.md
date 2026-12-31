## Build 0.8.0 additions

### New files

- `apps/api/app/api/point_in_time.py` — point-in-time fact/bar endpoints, CSV and local tick-archive import, and historical replay APIs.
- `apps/api/app/domain/point_in_time_schemas.py` — request schemas and the three allowed availability-policy names.
- `apps/api/app/services/point_in_time.py` — append-only facts and bars, timestamp validation, source identity, revisions, as-of snapshots and point-in-time archive summaries.
- `apps/api/app/services/historical_replay.py` — chronological replay clock, immutable snapshot persistence, shared-orchestrator invocation, replay session/step audit reads.
- `apps/dashboard/src/PointInTimeReplayPanel.tsx` — Data Hub UI for temporal CSV import, replay policy selection, historical run and saved session inspection.
- `tests/test_point_in_time_replay.py` — tests revision timing, unknown-availability exclusion, completed-bar gating, invalid CSV validation and shared-orchestrator replay.
- `docs/BUILD_0.8.0_HANDOFF.txt` — release addendum for the authoritative master TXT.
- `docs/BUILD_0.8.0_INVENTORY_APPENDIX.md` — this source/function inventory appendix.
- `scripts/apply-build-0.8.0.py` — additive local schema initialization, Data Hub wiring and idempotent handoff/inventory update.

### Replaced files

- `apps/api/app/core/database.py` — retains existing Build 0.7.0 schema and adds `pit_facts`, `pit_bars`, `replay_sessions`, `replay_snapshots` and `replay_steps`.
- `apps/api/app/main.py` — registers the Build 0.8.0 point-in-time/replay router and updates API metadata.
- `apps/api/app/services/agent_runtime.py` — allows agent start/finish/failure traces to use an injected logical replay clock; default live/research scans continue to use UTC wall time.
- `apps/api/app/services/orchestrator.py` — accepts a caller-supplied immutable bar snapshot and logical timestamp; regular scans keep their prior database-reading behaviour.
- `apps/dashboard/src/DataHub.tsx` — mounts point-in-time replay UI and updates its release label.
- `README.md`, `apps/api/README.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_STATUS.md` — Build 0.8.0 user guidance, temporal model, API, limits and explicit boundaries.

### New named definitions

- `point_in_time.py`: `_dt`, `_canonical`, `_available`, `record_fact`, `list_facts_as_of`, `record_bar`, `import_bars_csv`, `read_bars_as_of`, `get_point_in_time_summary`, `import_tick_archive_range`.
- `historical_replay.py`: `_replay_times`, `run_historical_replay`, `list_replay_sessions`, `get_replay_session`, `list_replay_steps`.
- `point_in_time.py` API router: `point_in_time_summary`, `create_point_in_time_fact`, `point_in_time_facts`, `import_point_in_time_bars`, `import_point_in_time_tick_archive`, `point_in_time_bars`, `replay_run`, `replay_sessions`, `replay_session`, `replay_session_steps`.
- `point_in_time_schemas.py`: `PointInTimeFactCreate`, `ReplayRequest`.
- `PointInTimeReplayPanel.tsx`: `PointInTimeReplayPanel`, `refresh`, `uploadBars`, `importTickArchive`, `createFact`, `runReplay`.
- `apply-build-0.8.0.py`: `patch_once`, `main`.
- `test_point_in_time_replay.py`: `_iso`, `test_fact_revisions_only_appear_after_their_policy_availability`, `test_unknown_availability_is_not_in_public_or_source_reconstruction`, `test_pit_bar_is_hidden_until_both_bar_close_and_available_time`, `test_invalid_pit_csv_does_not_partially_import`, `test_historical_replay_runs_shared_agents_on_each_simulated_bar_close`, `test_fact_availability_between_candles_creates_its_own_replay_point`, `test_observed_policy_uses_actual_ingest_time_not_event_time`, `test_tick_archive_import_stores_mid_ohlc_and_separate_tick_count`.

### Behaviour and data-safety notes

Legacy `events` and `bars` rows are deliberately not migrated with guessed availability times. `observed_at` is assigned by Nexora at actual import/receipt time. Public replay requires `public_available_at`; source reconstruction requires explicit `source_available_at`; all bars must also have completed by `bar_close_time`. Multiple source archives require explicit source selection. Replay steps retain exact source IDs, snapshot hash, agent trace and simulated UTC time.

The temporal fact snapshot is recorded and visible to the run trace. A dedicated news/macro interpretation strategy/agent and external source connectors are explicitly deferred to Build 0.9.0. Build 0.8.0 is decision replay only and does not simulate fills or orders.


### Updated cumulative definition counts

- Python named function/method definitions: **203** (142 application, 48 tests/fixtures, 13 updater/tooling).
- TypeScript/TSX named function/component definitions: **32**.
- Total named definitions: **235**.
