# Build 1.0.0 inventory appendix

New files:

- `apps/api/app/providers/mt5_live.py` — lazy, read-only MT5 terminal provider. Named methods: `_module`, `connect`, `_get`, `snapshot`, `disconnect`.
- `apps/api/app/services/live_market_data.py` — configuration gates, connection lifecycle, append-only quote snapshot persistence and retrieval. Named functions/methods: `_utc_now`, `LiveMarketDataService.__init__`, `_ensure_schema`, `_guard_configuration`, `connect`, `capture_snapshot`, `disconnect`, `status`, `history`, `reset_for_tests`.
- `apps/api/app/api/live_market.py` — read-only live-market status, connect, snapshot, disconnect and history routes. Named functions: `status`, `connect`, `snapshot`, `disconnect`, `snapshots`.
- `apps/dashboard/src/LiveMarketPanel.tsx` — Data Hub panel for explicit connection/snapshot controls and seven-pair quote display. Named helpers/components: `formatPrice`, `formatTime`, `LiveMarketPanel`.
- `tests/test_live_market_data.py` — fake-provider and fake-terminal regression tests.
- `requirements-mt5.txt` — optional Windows-only MetaTrader5 wheel; it is not part of the standard offline/CI requirements.
- `docs/BUILD_1.0.0_HANDOFF.txt` — scope, setup, API, constraints and validation boundary.

- `scripts/apply-build-1.0.0.py` — named functions: `write_text`, `patch_once`, `append_once`, `patch_config`, `patch_main`, `patch_dashboard`, `patch_env_example`, `patch_provider_matrix`, `patch_project_docs`, `patch_master_handoff`, `validate_target_layout`, `main` (12).

Named-definition counts added by this overlay: provider methods 5; service functions/methods 10; API route functions 5; dashboard named helpers/components 3; test functions 5 plus fixture `fake_mt5_bridge`; updater functions 12. These counts exclude anonymous callbacks and imported library methods.

This is an appendix for Build 1.0.0. The existing full inventory remains authoritative for earlier builds. Generated Python/TypeScript caches and runtime data are excluded from the source overlay.
