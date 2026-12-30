# Update procedure (no backup copies)

1. Download the latest `Multi-Market-Quant-Build-*.zip` provided with the update.
2. Close the running API and dashboard windows.
3. Extract the ZIP into the existing `D:\Project - S` folder.
4. When Windows asks, choose **Replace the files in the destination**. Do not extract into a nested second copy of the project.
5. Do not delete the `.data` folder: it stores local bars, events, decisions and paper records and is deliberately not part of the update ZIP.
6. Run `scripts\setup-windows.ps1` only when dependencies or versions have changed; otherwise run `scripts\start-local.ps1`.
7. Keep the TXT master in `Everything about project\Everythign about Project.txt`. Upload the newest copy in a future chat before requesting the next software update.

The ZIP contains no automatic backup mechanism and does not overwrite `.data`, `.env`, `.venv` or `node_modules`. Existing source files with matching paths are replaced when the user selects Replace.
