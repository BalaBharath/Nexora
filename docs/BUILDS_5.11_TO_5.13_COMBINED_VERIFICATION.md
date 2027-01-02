# Nexora Builds 5.11–5.13 — Combined System Verification Release

## Baseline and release policy

Baseline: `BalaBharath/Nexora` `main` at `453f533c42e5c475cebc12c6e32bd8677a17fee5` (Build 5.10.0).

Release target: `5.13.0`.

This is one local-first overlay containing the three planned verification milestones. It adds no new trading strategy, market-data provider, data-ingestion job, broker adapter, or execution route. It must be applied and verified locally before owner review. Do not commit or push before the owner approves the completed local result.

## Why these three milestones are combined

Builds 5.11, 5.12 and 5.13 are a sequence of verification work around the existing strategy, risk, paper execution and reconciliation features. They can be delivered in one additive package because they do not require three independent production schema migrations. The combined test suite is grouped by milestone so failures remain attributable.

## Build 5.11 — End-to-end simulated trading lifecycle

The integration test drives the existing application path:

1. Submit a completed-bar RSI strategy evaluation through `/api/algorithm-engine/evaluate`.
2. Confirm the result is a decision (`DECISION_READY`) and explicitly `NOT_SUBMITTED`.
3. Verify that evaluation alone did not create an order, fill or position.
4. Read the selected Historical-Paper portfolio risk snapshot.
5. Submit a paper entry carrying the strategy ID and immutable decision ID through `/api/paper-engine/orders`.
6. Fill it with a timestamped, source-identified historical bid/ask quote.
7. Attach simulated protective levels.
8. Close the simulated position with a later quote and verify realized gross P&L.
9. Read the shared ledger and run the existing reconciliation report; require a consistent result.

This deliberately preserves separation between strategy decision, risk governance and paper execution. It does not turn a strategy signal into an automatic order.

## Build 5.12 — Failure-path and resilience regression

The tests exercise important fail-closed conditions through the public API:

- A disconnected Live-Paper quote adapter rejects a new entry, and the rejected order cannot be filled.
- A Historical-Paper fill using a different provider/source is rejected.
- A quote whose event/availability time predates the strategy decision is rejected as future-data leakage.
- An attempted overfill is rejected without changing the accepted partial fill.
- Cancelling a partially filled order preserves the actual filled quantity and prevents later fills.

Earlier 5.8–5.10 tests continue to cover idempotent retries, reserved exit quantity, mode-aware exposure limits, reconciliation anomalies and append-only audit records. The combined suite supplements rather than replaces those regressions.

## Build 5.13 — Final application contract and ledger audit

- Check the final API release marker and required strategy/paper/reconciliation routes.
- Confirm `LIVE_REAL` is rejected by schema validation and no order, fill or position is created.
- Run reconciliation twice, check each run is separately recorded, and verify the authoritative order, fill, position and lifecycle-event tables are byte-for-byte equivalent at the row level before and after the audit.
- Verify that reconciliation is diagnostic and read-only; it does not repair the underlying ledger.
- Run a manifest hash audit for every file listed in `BUILD_MANIFEST.json`.

## What this package changes

- `apps/api/app/main.py`: API/root release version moves from `5.10.0` to `5.13.0`.
- `README.md`: identifies the combined verification release and its safety boundary.
- `tests/test_build_5_11_to_5_13.py`: adds the milestone-labelled system integration and failure tests.
- `scripts/apply-build-5.11-to-5.13.py`: baseline-locked, local-only overlay updater.
- `scripts/audit-build-5.11-to-5.13.py`: verifies manifest blob hashes and hard-disabled live execution.
- `BUILD_MANIFEST.json`: records exact tracked source hashes and pending local validation requirements.

No existing trading service or database schema is rewritten by this overlay. The updater only updates the API release marker, README and manifest, and adds the test/docs/audit files.

## Windows apply and verification

From `D:\Project - S`:

```powershell
# 1. Confirm the expected baseline before extracting/applying the overlay.
git switch main
git pull --ff-only origin main
git rev-parse HEAD

# Expected SHA:
# 453f533c42e5c475cebc12c6e32bd8677a17fee5

# 2. Extract the ZIP into D:\Project - S, preserving the folder structure.
# 3. Apply the combined package.
.\.venv\Scripts\python.exe .\scripts\apply-build-5.11-to-5.13.py

# 4. Run the combined milestone tests.
.\.venv\Scripts\python.exe -m pytest tests\test_build_5_11_to_5_13.py -q

# 5. Run the release manifest/safety audit.
.\.venv\Scripts\python.exe .\scripts\audit-build-5.11-to-5.13.py

# 6. Run the complete existing backend suite and dashboard production build.
.\scripts\run-tests.ps1

# 7. Review the final source diff and ensure only the intended files changed.
git diff --check
git diff --stat
git status --short
```

The complete `scripts\run-tests.ps1` run is required even when the focused tests pass. It runs the backend pytest suite and `npm run build` for the dashboard. The release audit checks source hashes; it is not a replacement for pytest or the dashboard build.

## Safety / exclusions

- `LIVE_TRADING_ENABLED` remains hard-coded false.
- `LIVE_REAL` remains unsupported by the paper-engine contract.
- Paper fills remain simulated records; this package does not send broker orders.
- Live-Paper still requires the existing read-only market-data bridge and fails closed when disconnected.
- Historical-Paper tests use small deterministic in-memory/test-database fixtures; no external historical data is downloaded.
- No `.data/`, `.env`, `.venv/`, `node_modules/`, SQLite database, broker credential, API key, tick archive or downloaded market-data file is included.
- The updater makes no provider network request, does not touch archives, does not submit paper orders and does not change risk policy.

## Completion criteria

Do not call Builds 5.11–5.13 complete until all of the following are demonstrated on the user's local Windows project:

1. The updater finishes and verifies every manifest entry.
2. The new milestone tests pass.
3. The release audit passes.
4. `scripts\run-tests.ps1` exits with code 0, including the entire backend suite and dashboard production build.
5. The user reviews `git diff`, `git status`, and confirms no local secrets/runtime archives are staged.
6. The user explicitly approves the single commit/push to `main`.
7. The exact GitHub push-triggered CI run completes successfully.

Only after these engineering milestones are completed and verified should the next package tackle the final historical-data acquisition, completeness, provenance, storage and backfill work. This release must not start that work.
