NEXORA BUILDS 5.14–5.18 — COMBINED HISTORICAL ARCHIVE READINESS SOFTWARE

Baseline main commit:
a8d49c4f2c5e5d262b8bed9c5a3232c98f2d7e13

Release target: 5.18.0

Package files:
- apps/api/app/services/archive_readiness.py
- scripts/audit-forex-archive-range.py
- scripts/audit-build-5.14-to-5.18.py
- tests/test_archive_readiness.py
- docs/BUILDS_5.14_TO_5.18_ARCHIVE_READINESS.md
- docs/SOFTWARE_COMPLETION_BEFORE_FINAL_DATA.md
- scripts/apply-build-5.14-to-5.18.py

Updater also modifies:
- apps/api/app/api/data_operations.py
- apps/api/app/main.py
- README.md
- BUILD_MANIFEST.json

Apply from D:\Project - S after local main is updated to the exact baseline:
  .\.venv\Scripts\python.exe .\scripts\apply-build-5.14-to-5.18.py
  .\.venv\Scripts\python.exe -m pytest tests\test_archive_readiness.py -q
  .\.venv\Scripts\python.exe .\scripts\audit-build-5.14-to-5.18.py
  .\scripts\run-tests.ps1

The archive readiness CLI is plan-only by default. Use --audit only when you explicitly want a full read-only audit; it writes a separate report under .data\archive_readiness. Neither mode downloads market data.

This is not the final full-history download and does not declare all product software complete. Remaining software requirements and the required order before the final data download are in docs\SOFTWARE_COMPLETION_BEFORE_FINAL_DATA.md.

No commit or push is part of applying/testing. Review the diff and obtain approval after all local validations pass. Never stage .data, .env, SQLite databases, BI5/Parquet archives, credentials or generated reports. LIVE_TRADING_ENABLED remains hard-disabled.
