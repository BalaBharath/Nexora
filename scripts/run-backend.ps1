$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not (Test-Path .venv\Scripts\python.exe)) { throw 'Run scripts\setup-windows.ps1 first.' }
$env:APP_DATA_DIR=Join-Path $Root '.data'
& .\.venv\Scripts\python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000
