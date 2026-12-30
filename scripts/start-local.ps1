$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
if (-not (Test-Path (Join-Path $Root '.venv\Scripts\python.exe'))) { throw 'Run scripts\setup-windows.ps1 first.' }
if (-not (Test-Path (Join-Path $Root 'apps\dashboard\node_modules'))) { throw 'Frontend dependencies missing. Run scripts\setup-windows.ps1 first.' }
Start-Process powershell -ArgumentList '-NoExit','-ExecutionPolicy','Bypass','-File',(Join-Path $Root 'scripts\run-backend.ps1') -WorkingDirectory $Root
Start-Sleep -Seconds 2
Start-Process powershell -ArgumentList '-NoExit','-ExecutionPolicy','Bypass','-File',(Join-Path $Root 'scripts\run-dashboard.ps1') -WorkingDirectory $Root
Start-Sleep -Seconds 2
Start-Process 'http://127.0.0.1:5173'
Write-Host 'Backend: http://127.0.0.1:8000/docs | Dashboard: http://127.0.0.1:5173' -ForegroundColor Green
