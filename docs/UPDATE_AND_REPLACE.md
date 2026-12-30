# Build 0.5.0 update procedure

1. Download the Nexora Build 0.5.0 Forex-only overlay ZIP.
2. Close the running API and dashboard windows.
3. Extract the ZIP directly into `D:\Project - S`, preserving the existing folder structure.
4. Run `python scripts\apply-build-0.5.0.py` from the project root.
5. Run `scripts\run-tests.ps1`; then open `apps\dashboard` and run `npm run build` if the test script does not already build it.
6. Do not delete `.data`: it stores local bars, events, decisions and paper records. This release deliberately retains old non-Forex database rows but hides them from the active Forex UI and registry.
7. Do not overwrite `.env`, `.venv`, `node_modules` or user runtime files. The updater does not modify `.env` or `.data`.

No backup copies are created. The updater checks expected source snippets before changing them and stops if the local source differs from the expected Build 0.4.0 baseline. Review the error rather than forcing a partial update.
