NEXORA BUILD 4.5.1 — HISTORICAL DATA QUALITY GATE HOTFIX

1. Extract this ZIP into D:\Project - S (merge/overwrite files).
2. Run:
   .\.venv\Scripts\python.exe .\scripts\apply-build-4.5.1.py
3. Test:
   .\.venv\Scripts\python.exe -m pytest tests\test_data_quality.py -q
   .\scripts\run-tests.ps1

Only tick_archive.py is changed by the updater. This hotfix does not download data,
change local archive contents, run database migrations, or enable real execution.
See docs\BUILD_4.5.1_HOTFIX.md.
