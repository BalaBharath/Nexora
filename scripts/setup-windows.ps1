$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "Setting up Multi-Market Quant in $Root" -ForegroundColor Cyan
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { py -3 -m venv .venv } else { python -m venv .venv }
$pythonVersion = & .\.venv\Scripts\python.exe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$pythonParts = $pythonVersion.Split('.')
if (([int]$pythonParts[0] -lt 3) -or (([int]$pythonParts[0] -eq 3) -and ([int]$pythonParts[1] -lt 11))) { throw "Python $pythonVersion found. Python 3.11 or newer is required." }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) { throw 'Node.js is missing. Install Node.js 22.12+ and reopen PowerShell.' }
$nodeVersion = node -p "process.versions.node"
$major = [int]($nodeVersion.Split('.')[0]); $minor = [int]($nodeVersion.Split('.')[1])
if (($major -lt 22) -or (($major -eq 22) -and ($minor -lt 12))) { throw "Node.js $nodeVersion found. Vite build requires Node 22.12+ (or supported newer major)." }
Push-Location apps\dashboard
npm install
Pop-Location
New-Item -ItemType Directory -Force .data | Out-Null
Write-Host 'Setup complete. Run .\scripts\start-local.ps1' -ForegroundColor Green
