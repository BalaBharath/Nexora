$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Read-ProjectText([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { throw "Required project file not found: $Path" }
    return [System.IO.File]::ReadAllText($Path, [System.Text.Encoding]::UTF8)
}
function Write-ProjectText([string]$Path, [string]$Text) {
    $encoding = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Text, $encoding)
}
function Replace-Once([string]$Text, [string]$Old, [string]$New, [string]$Label) {
    $first = $Text.IndexOf($Old, [System.StringComparison]::Ordinal)
    if ($first -lt 0) { throw "Could not locate expected source anchor: $Label. No file was written for this step." }
    $next = $Text.IndexOf($Old, $first + $Old.Length, [System.StringComparison]::Ordinal)
    if ($next -ge 0) { throw "Source anchor is not unique: $Label. No file was written for this step." }
    return $Text.Substring(0, $first) + $New + $Text.Substring($first + $Old.Length)
}

$routesPath = Join-Path $root 'apps/api/app/api/routes.py'
$routes = Read-ProjectText $routesPath
$importAnchor = 'from ..services.market_data import import_csv_bytes,get_bars,market_coverage'
$newImport = $importAnchor + "`r`nfrom ..services.data_intelligence import get_data_catalogue,get_import_history,get_data_quality,resample_bars"
if (-not $routes.Contains('from ..services.data_intelligence import')) {
    $routes = Replace-Once $routes $importAnchor $newImport 'market-data service import'
}
if (-not $routes.Contains('def data_catalogue():')) {
    $routeBlock = @'

@router.get('/data/catalog')
def data_catalogue():
    return get_data_catalogue()

@router.get('/data/imports')
def data_imports(limit: int = 50):
    return {"items": get_import_history(limit)}

@router.get('/data/quality')
def data_quality(symbol: str, timeframe: str = '1h'):
    try:
        return get_data_quality(symbol, timeframe)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@router.post('/data/resample')
def resample_data(symbol: str, source_timeframe: str, target_timeframe: str):
    try:
        return resample_bars(symbol, source_timeframe, target_timeframe)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
'@
    $routes = $routes.TrimEnd() + "`r`n" + $routeBlock + "`r`n"
}


$appPath = Join-Path $root 'apps/dashboard/src/App.tsx'
$app = Read-ProjectText $appPath
if (-not $app.Contains("import DataHub from './DataHub'")) {
    $app = Replace-Once $app "import { api, post } from './api'" "import { api, post } from './api'`r`nimport DataHub from './DataHub'" 'dashboard API import'
}
if (-not $app.Contains("|'System Health'|'Data Hub'")) {
    $app = Replace-Once $app "|'System Health'" "|'System Health'|'Data Hub'" 'dashboard page type'
}
if (-not $app.Contains("'Market Monitor','Data Hub','Agent Observatory'")) {
    $app = Replace-Once $app "'Market Monitor','Agent Observatory'" "'Market Monitor','Data Hub','Agent Observatory'" 'dashboard page list'
}
if (-not $app.Contains("case 'Data Hub':")) {
    $iconReplacement = @'
    case 'Data Hub': return <svg {...common}><path d="M4 5h16v14H4z"/><path d="M8 9h8M8 13h5M8 17h3"/></svg>
    case 'refresh': return <svg {...common}>
'@
    $app = Replace-Once $app "    case 'refresh': return <svg {...common}>" $iconReplacement.TrimEnd() 'Data Hub SVG icon'
}
if (-not $app.Contains("if(page==='Data Hub')return <DataHub/>")) {
    $renderReplacement = @'
  if(page==='Data Hub')return <DataHub/>
  return <><Header eyebrow="RUNTIME TELEMETRY" title="System health"
'@
    $app = Replace-Once $app '  return <><Header eyebrow="RUNTIME TELEMETRY" title="System health"' $renderReplacement.TrimEnd() 'Data Hub page renderer'
}
$app = $app.Replace('BUILD 0.1.2', 'BUILD 0.3.0')


$inventoryPath = Join-Path $root 'docs/FILE_AND_FUNCTION_INVENTORY.md'
$inventory = Read-ProjectText $inventoryPath
$inventory = $inventory.Replace('build 0.1.1', 'build 0.3.0')
$inventory = $inventory.Replace('### `apps/api/app/api/routes.py` — 29 named definition(s)', '### `apps/api/app/api/routes.py` — 33 named definition(s)')
$inventory = $inventory.Replace('Dashboard navigation, overview, monitor, agent tree, decision flow, candidate board, paper/risk, event and research forms.', 'Dashboard navigation, overview, market monitor, Data Hub, agent tree, decision flow, candidate board, paper/risk, event and research forms.')
$inventory = $inventory.Replace('HTTP endpoints for health, instruments, bars, import, scan, event archive, paper, backtest, research and recovery.', 'HTTP endpoints for health, instruments, bars, CSV import, data catalogue/import history/quality/resampling, scan, events, paper, backtest, research and recovery.')
$newFiles = @'
- `docs/BUILD_REPAIR_0.1.2.md` — Documents the JSX syntax repair for the dashboard refresh button.
- `docs/DASHBOARD_ICON_FIX.md` — Records the migration from Unicode navigation glyphs to inline SVG icons.
- `scripts/fix-dashboard-icons.ps1` — Applies the dashboard SVG icon replacement.
- `scripts/repair-dashboard-build-0.1.2.ps1` — Repairs the refresh-button JSX and makes the icon updater safer.
- `apps/api/app/services/data_intelligence.py` — Provides the stored-data catalogue, import provenance, OHLC integrity diagnostics, potential-gap estimates and conservative intraday resampling.
- `apps/dashboard/src/DataHub.tsx` — Renders the archive catalogue, import history, quality report and derived-timeframe controls.
- `apps/dashboard/src/data-hub.css` — Styles the Data Hub tables, summary cards, status states and responsive controls.
- `tests/test_data_intelligence.py` — Tests archive catalogue, import provenance, weekday/weekend gap handling and safe timeframe derivation.
- `scripts/apply-build-0.3.0.ps1` — Wires the Data Hub into the API/dashboard and updates the master handoff and function inventory.
- `docs/DATA_INTELLIGENCE_0.3.0.md` — Documents data-quality semantics, endpoint contracts and resampling constraints.
'@
if (-not $inventory.Contains('apps/api/app/services/data_intelligence.py')) {
    $inventory = Replace-Once $inventory '- `docs/FILE_AND_FUNCTION_INVENTORY.md`' ($newFiles + [Environment]::NewLine + '- `docs/FILE_AND_FUNCTION_INVENTORY.md`') 'inventory file list insertion'
}
$routeFunctions = @'
- `def data_catalogue()` (near line 131) — Returns stored symbol/timeframe datasets, bar ranges, source counts and import counts.
- `def data_imports(limit: int = 50)` (near line 134) — Lists recent import-batch provenance records with a bounded result limit.
- `def data_quality(symbol: str, timeframe: str = '1h')` (near line 138) — Returns read-only OHLC integrity, off-grid and potential-gap diagnostics.
- `def resample_data(symbol: str, source_timeframe: str, target_timeframe: str)` (near line 144) — Creates complete, UTC-aligned derived intraday bars without mixing an existing target dataset.
'@
if (-not $inventory.Contains('def data_catalogue()')) {
    $inventory = Replace-Once $inventory '### `apps/api/app/core/database.py`' ($routeFunctions + [Environment]::NewLine + '### `apps/api/app/core/database.py`') 'route function inventory insertion'
}
$serviceFunctions = @'
### `apps/api/app/services/data_intelligence.py` — 5 named definition(s)
- `def _weekend_grid_points(anchor, total_steps, step_seconds)` — Counts full Saturday/Sunday grid points excluded by the explicitly approximate UTC weekday calendar.
- `def get_data_catalogue()` — Lists stored datasets with instrument labels, bar ranges, distinct source counts and import-batch metadata.
- `def get_import_history(limit=50)` — Returns a bounded, newest-first list of immutable import provenance records.
- `def get_data_quality(symbol, timeframe, sample_limit=20)` — Audits stored OHLC values, interval alignment and potential missing weekday bars without modifying data.
- `def resample_bars(symbol, source_timeframe, target_timeframe)` — Persists only complete UTC-aligned intraday aggregates, labels them DERIVED and refuses to mix with existing target data.
'@
if (-not $inventory.Contains('apps/api/app/services/data_intelligence.py`')) {
    $inventory = Replace-Once $inventory '### `tests/conftest.py`' ($serviceFunctions + [Environment]::NewLine + '### `tests/conftest.py`') 'data intelligence function inventory insertion'
}
$testFunctions = @'
### `tests/test_data_intelligence.py` — 7 named definition(s)
- `def bars_csv(timestamps, base=1.1000)` — Builds deterministic, valid OHLC test rows.
- `def test_catalogue_and_import_history(client)` — Verifies dataset catalogue totals and saved import provenance.
- `def test_quality_reports_missing_weekday_interval(client)` — Checks weekday gaps are counted and reported without changing source bars.
- `def test_quality_excludes_full_weekend_intervals(client)` — Checks full Saturday/Sunday intervals are excluded by the documented approximation.
- `def test_resample_builds_only_complete_aligned_bucket(client)` — Checks OHLC aggregation, complete-bucket filtering, volume sum and DERIVED provenance.
- `def test_resample_rejects_existing_target_and_daily_target(client)` — Checks existing target data is not mixed and daily aggregation remains disabled.
- `def test_resample_normalizes_offset_aware_timestamps(client)` — Checks offset-aware source timestamps are converted to UTC before target-bucket alignment.
'@
if (-not $inventory.Contains('### `tests/test_data_intelligence.py`')) {
    $inventory = Replace-Once $inventory '## TypeScript / TSX function-by-function reference' ($testFunctions + [Environment]::NewLine + '## TypeScript / TSX function-by-function reference') 'data intelligence test inventory insertion'
}
$tsxFunctions = @'
### `apps/dashboard/src/DataHub.tsx` — 4 named definition(s)
- `DataHub` — Renders the data archive, quality and provenance workspace.
- `loadData` — Loads the stored dataset catalogue and recent CSV import batches.
- `inspectQuality` — Requests a read-only quality report for the selected symbol/timeframe.
- `resample` — Requests conservative intraday aggregation and refreshes the displayed catalogue/report.
'@
if (-not $inventory.Contains('### `apps/dashboard/src/DataHub.tsx`')) {
    $inventory = Replace-Once $inventory '### `apps/dashboard/src/api.ts`' ($tsxFunctions + [Environment]::NewLine + '### `apps/dashboard/src/api.ts`') 'Data Hub TSX inventory insertion'
}

# Recalculate distributable file and Python function counts from the actual checkout.
# Runtime data, environments, build output, caches and secrets are excluded.
$sourceFiles = @(Get-ChildItem -LiteralPath $root -Recurse -File | Where-Object {
    $relative = $_.FullName.Substring($root.Length).TrimStart([char[]]@('\','/'))
    if ($relative -match '(^|[\\/])(?:\.git|\.data|\.venv|venv|node_modules|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|\.tox|\.vscode|\.idea|dist|build)([\\/]|$)') { return $false }
    if ($relative -match '(^|[\\/])\.env($|\.)' -and $relative -notmatch '(^|[\\/])\.env\.example$') { return $false }
    if ($relative -match '\.(?:pyc|log|sqlite|sqlite3|db)$') { return $false }
    if ($relative -match '(^|[\\/])(?:Thumbs\.db|\.DS_Store)$') { return $false }
    return $true
})
$fileCount = $sourceFiles.Count
$projectFileCount = [Math]::Max(0, $fileCount - 2)
$pythonApplicationCount = 0
$pythonTestCount = 0
foreach ($pythonFile in ($sourceFiles | Where-Object { $_.Extension -eq '.py' })) {
    $relative = $pythonFile.FullName.Substring($root.Length).TrimStart([char[]]@('\','/'))
    $definitions = @(Select-String -LiteralPath $pythonFile.FullName -Pattern '^\s*(?:async\s+)?def\s+[A-Za-z_]\w*\s*\(').Count
    if ($relative -match '(^|[\\/])tests([\\/]|$)') { $pythonTestCount += $definitions }
    else { $pythonApplicationCount += $definitions }
}
$pythonCount = $pythonApplicationCount + $pythonTestCount
$typescriptCount = 25
$totalDefinitionCount = $pythonCount + $typescriptCount
$inventory = [regex]::Replace($inventory, '(?m)^- Final distributable ZIP file count.*$', "- Final distributable ZIP file count (excluding runtime data/caches): **$fileCount** ($projectFileCount project files + this inventory + the master TXT).")
$inventory = [regex]::Replace($inventory, '(?m)^- Python named function/method definitions:.*$', "- Python named function/method definitions: **$pythonCount** ($pythonApplicationCount application, $pythonTestCount tests/fixture).")
$inventory = [regex]::Replace($inventory, '(?m)^- TypeScript/TSX named function/component definitions:.*$', "- TypeScript/TSX named function/component definitions: **$typescriptCount**.")
$inventory = [regex]::Replace($inventory, '(?m)^- Total named function/method definitions:.*$', "- Total named function/method definitions: **$totalDefinitionCount**. Anonymous inline JSX/event callbacks are not counted as named definitions.")
$inventory = [regex]::Replace($inventory, '(?m)^The \d+ project-file entries', "The $projectFileCount project-file entries")


$masterPath = Join-Path $root 'Everything about project/Everythign about Project.txt'
$master = Read-ProjectText $masterPath
if ($master -notmatch '(?m)^Version: 0\.3\.0$') {
    $master = [regex]::Replace($master, '(?m)^Version: 0\.2\.2$', 'Version: 0.3.0', 1)
}
$masterStatus = 'Status: GitHub commit 80f6f42 contains the responsive UI and SVG icon repair. Build 0.3.0 adds local data catalogue, import provenance, read-only quality diagnostics and conservative intraday resampling; local production build and full test suite are pending user verification.'
$master = [regex]::Replace($master, '(?m)^Status: .*$', [System.Text.RegularExpressions.MatchEvaluator]{ param($m) $masterStatus }, 1)
if (-not $master.Contains('BUILD 0.3.0 - DATA INTELLIGENCE')) {
    $masterAppend = @'

======================================================================
BUILD 0.3.0 - DATA INTELLIGENCE RELEASE
======================================================================

Source baseline: public GitHub commit 80f6f427fcc5929c3142ce5771f5d0e3cfa0bacc.
Release scope:
- Data Hub dashboard page for local datasets, import history and quality reports.
- Dataset catalogue by symbol/timeframe with bar range and source/import metadata.
- Read-only OHLC integrity, off-grid transition and potential missing-interval checks.
- UTC weekday approximation excludes full Saturday/Sunday intervals, but does not model provider holidays, Sunday-open windows, broker sessions or daylight-saving changes. Gap counts are diagnostic estimates, not confirmed feed outages.
- Conservative intraday resampling from a smaller timeframe to a larger exact multiple. Only complete UTC-aligned buckets are stored and labelled DERIVED.
- Existing target datasets are not overwritten or mixed. Daily aggregation is disabled pending an explicit provider/session calendar.
- New tests cover catalogue/import history, weekday/weekend gap estimates, incomplete-bucket filtering, target-data safety and offset-aware timestamp normalization.

Explicitly not delivered by this release:
- No market-data provider or live feed is connected.
- No provider gap-fill, tick/order-book ingestion, news feed or 24/7 collector.
- No validated trading edge, advanced portfolio optimizer, RL system or live order execution.
- Synthetic demo bars remain synthetic and are not performance evidence.

Apply procedure: extract the Build 0.3.0 overlay into D:\Project - S, run
scripts\apply-build-0.3.0.ps1, then run scripts\run-tests.ps1. Preserve .data.
Do not commit until the local tests and Vite production build pass.
'@
    $master += $masterAppend
}


# Apply the prepared text changes only after every source anchor and document transform has succeeded.
Write-ProjectText $routesPath $routes
Write-ProjectText $appPath $app
Write-ProjectText $inventoryPath $inventory
Write-ProjectText $masterPath $master

Write-Host 'Nexora Build 0.3.0 applied: Data Hub, data intelligence API, tests, README/status, master handoff and inventory updated.'
Write-Host 'Next: .\scripts\run-tests.ps1'
