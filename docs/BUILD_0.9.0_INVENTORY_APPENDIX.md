## Build 0.9.0 additions

### New files

- `apps/api/app/api/news_macro.py` — provider status, news sync, macro sync, calendar CSV import and recent fact endpoints.
- `apps/api/app/domain/news_macro_schemas.py` — validated GDELT/FRED request models.
- `apps/api/app/services/news_macro_connectors.py` — GDELT DOC and bounded GKG 2.1 ingestion, FRED/ALFRED, revision-safe fact ingestion, timestamped calendar CSV and provider sync auditing.
- `apps/api/app/services/news_macro_intelligence.py` — deterministic currency/pair relevance routing, heuristic impact tiers, categorical source/timestamp provenance assessment and replay-context summarization.
- `apps/dashboard/src/NewsMacroPanel.tsx` — Data Hub UI for news sync, macro import and recent fact review.
- `tests/test_news_macro_intelligence.py` — offline tests for currency routing, pair mapping, impact tier semantics, replay fact summaries and provider timestamp handling.
- `docs/BUILD_0.9.0_HANDOFF.txt` — complete release addendum.
- `docs/BUILD_0.9.0_INVENTORY_APPENDIX.md` — this inventory appendix.
- `docs/PROVIDER_SETUP_BUILD_0.9.0.md` — provider setup, API boundaries and data-use cautions.
- `scripts/apply-build-0.9.0.py` — idempotent API/UI wiring, additive sync audit schema, release metadata and handoff update.
- `scripts/import-gdelt-gkg.py` — explicit, bounded GDELT GKG daily archive importer with plan-only mode.
- `BUILD_0.9.0_FILE_MANIFEST.txt` — overlay file list, size and SHA-256.

### Existing files patched by updater

- `apps/api/app/core/database.py` — adds append-only `intelligence_sync_runs` audit table/index/triggers; does not alter historical fact/bar schemas.
- `apps/api/app/main.py` — registers the new API router and updates release metadata.
- `apps/api/app/services/orchestrator.py` — invokes `news_macro_intelligence` using facts in the already-created historical point-in-time snapshot, or server-observed facts for a current scan; passes symbol-scoped context to agent trace and records it with the decision. Existing strategy and risk functions are unchanged.
- `apps/dashboard/src/DataHub.tsx` — mounts the news/macro panel.
- `apps/api/app/api/routes.py` — updates health/checkpoint release metadata.
- `pyproject.toml` — updates package version if present.
- `.env.example` — adds an empty optional `NEXORA_FRED_API_KEY` placeholder; the actual `.env` is never modified.
- `README.md`, `apps/api/README.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_STATUS.md` — append Build 0.9.0 guidance.
- `Everything about project/Everythign about Project.txt` — updates the authoritative master handoff version/status and appends the release record.
- `docs/FILE_AND_FUNCTION_INVENTORY.md` — appends the Build 0.9.0 source/function inventory.

### Operational boundaries

- No `.env`, `.data`, raw data, API key, broker credentials, caches, virtual environments or build output is included.
- `httpx` is already present in baseline requirements; no new dependency is introduced.
- GDELT DOC/FRED are contacted only by explicit UI/API actions. GDELT GKG daily archive downloads occur only when its CLI script is run without `--plan-only`. No startup network calls or scheduled downloads are added.
- GDELT `seendate` is treated as source first-seen time, not verified publisher publication time.
- FRED/ALFRED day-level vintage timestamps are conservatively mapped to UTC end-of-day for source-time replay.
- Unverified availability is not promoted into public-information replay. GKG `V2.1DATE` supplies source-reported `published_at`/`public_available_at` when present; the GDELT record-batch timestamp is retained as provenance only and is not treated as source availability. `event_time` is a publication-time proxy, not the real-world event occurrence time.
- News/macro relevance is context-only; no directional prediction, signal override or automatic order is created.
