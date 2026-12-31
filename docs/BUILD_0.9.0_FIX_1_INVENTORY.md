## Build 0.9.0 Fix 1 additions

### Updated implementation

- `apps/api/app/services/orchestrator.py` — restores the complete Build 0.8.0 shared orchestration path and attaches point-in-time-safe news/macro context to the root, per-symbol agent, candidate and decision traces.
- `scripts/apply-build-0.9.0.py` — validates the complete orchestrator integration instead of using an ambiguous partial string replacement that could target the wrong dictionary.

### Added regression tests

- `test_live_scan_runs_news_macro_agent_without_breaking_the_shared_pipeline` — confirms normal scans initialize current observed news/macro context and still complete without orders.
- `test_historical_news_macro_agent_uses_only_facts_available_in_each_snapshot` — confirms historical replay excludes a future fact and exposes it only at its point-in-time availability instant.

### Safety boundary

News/macro routing remains deterministic, context-only triage. It does not infer trade direction or change strategy/risk decisions. Historical replay is fail-closed and receives no present-day fallback facts.
