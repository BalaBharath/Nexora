# Nexora Build 5.8.0 — Order Lifecycle Reliability

## Baseline and release policy

Baseline: `BalaBharath/Nexora` `main` at `5ab46dc1eecf888dd7d31cead1b53421d99b4f42` (Builds 5.5.0–5.7.0).

This is a local-first source overlay. It is not a GitHub write. Do not commit or push until the local focused tests, complete project suite, dashboard build, manifest audit, and owner review pass.

## Scope

- Serialize order submission, fills, cancellation, and protection mutations with SQLite `BEGIN IMMEDIATE` so competing state transitions cannot validate against the same stale remaining quantity.
- Check existing order idempotency before querying the market-data adapter, so a retried Live-Paper submission can replay its accepted/rejected result after a source disconnect.
- Persist a request fingerprint with every new fill. A repeat using the same key and same request returns the original fill; reuse with different quantity/order/quote parameters is rejected.
- Verify old fills written before Build 5.8 using their stored fill quantity and historical quote attributes during idempotent replay.
- Reserve still-open quantity for accepted or partially-filled EXIT orders. A second EXIT cannot reserve units already allocated to an earlier pending EXIT.
- Make cancellation safe to retry: a repeated cancellation of an already-cancelled order returns the existing order without adding another event. A cancelled order cannot accept a later fill.
- Derive new internal close-order and close-fill keys from the SHA-256 digest of the caller key. This avoids collisions caused by truncating long caller keys. Existing pre-5.8 truncated keys are still recognized for the same position, but are not adopted when they belong to a different position.
- Make a repeated close request replay the original fill even after the position has reached CLOSED. A close retry with changed quantity, fee assumptions, slippage assumptions, decision time, or historical quote is rejected rather than silently treated as the original request.

## Safety boundaries

- `LIVE_REAL` remains unsupported and live broker execution remains hard-disabled.
- Live-Paper still obtains quotes from the already-connected read-only market-data adapter. Historical-Paper still requires explicit archived quotes and point-in-time validation.
- The update does not download market data, modify archives, create paper orders, or contact a broker.
- SQLite serialization reduces races within the existing single-database architecture. It does not claim distributed multi-database locking or exchange-grade execution guarantees.

## Local apply and validation on Windows

From `D:\Project - S`, after extracting the overlay into the project root:

```powershell
.\.venv\Scripts\python.exe .\scripts\apply-build-5.8.py
.\.venv\Scripts\python.exe -m pytest tests\test_order_lifecycle_reliability.py tests\test_unified_paper_engine.py tests\test_live_paper_unified_integration.py -q
.\scripts\run-tests.ps1
```

Then review `git diff --check`, `git status --short`, `git diff --stat`, the manifest hashes, and confirm `.env`, `.data`, SQLite databases, `.venv`, `node_modules`, credentials, and market archives are absent from the changes. Do not commit or push until all validation passes and the owner explicitly approves.

## Known validation limits

The overlay was prepared against the public source snapshot at the baseline SHA above. The packaging environment cannot execute the user's local Windows project, access `.data`/`.env`, or run their local runtime. The local commands above are mandatory; passing source-package checks is not a substitute for them.
