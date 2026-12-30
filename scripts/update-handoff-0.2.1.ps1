$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$masterPath = Join-Path $root 'Everything about project\Everythign about Project.txt'
$inventoryPath = Join-Path $root 'docs\FILE_AND_FUNCTION_INVENTORY.md'

foreach ($path in @($masterPath, $inventoryPath)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Required project document was not found: $path"
    }
}

function Update-InventoryText([string]$content) {
    $content = $content.Replace('File and function inventory — build 0.1.0', 'File and function inventory — build 0.1.1')
    $content = $content.Replace('FILE AND FUNCTION INVENTORY - BUILD 0.1.0', 'FILE AND FUNCTION INVENTORY - BUILD 0.1.1')
    $content = $content.Replace('**70** (68 project files + this inventory + the master TXT)', '**74** (72 project files + this inventory + the master TXT)')
    $content = $content.Replace('The 68 project-file entries below', 'The 72 project-file entries below')

    $packageLine = '- `apps/dashboard/package.json` — Frontend dependency declarations and Vite dev/build scripts.'
    $packageAddition = $packageLine + "`r`n" + '- `apps/dashboard/package-lock.json` — Locked frontend dependency versions used for repeatable npm installs.'
    if (-not $content.Contains('apps/dashboard/package-lock.json')) { $content = $content.Replace($packageLine, $packageAddition) }

    $styleLine = '- `apps/dashboard/src/styles.css` — Responsive dark operations-console visual system, tables, status indicators and layouts.'
    $styleAddition = '- `apps/dashboard/src/styles.css` — Base dark operations-console visual system, tables, status indicators and desktop layouts.' + "`r`n" + '- `apps/dashboard/src/responsive.css` — Breakpoint rules for tablet/mobile reflow, shrink-safe grids, wrapping and horizontally scrollable data tables.'
    if (-not $content.Contains('apps/dashboard/src/responsive.css')) { $content = $content.Replace($styleLine, $styleAddition) }

    $updateDocsLine = '- `docs/UPDATE_AND_REPLACE.md` — User instructions for replacing source files while preserving .data and creating no backups.'
    $updateDocsAddition = $updateDocsLine + "`r`n" + '- `docs/RESPONSIVE_UI.md` — Documents dashboard breakpoints, reflow behaviour and responsive layout safeguards.'
    if (-not $content.Contains('docs/RESPONSIVE_UI.md')) { $content = $content.Replace($updateDocsLine, $updateDocsAddition) }

    $startScriptLine = '- `scripts/start-local.ps1` — Opens separate local backend/frontend PowerShell windows and launches the dashboard.'
    $scriptAddition = $startScriptLine + "`r`n" + '- `scripts/update-handoff-0.2.1.ps1` — Updates the existing master handoff and file/function inventory for build 0.1.1.'
    if (-not $content.Contains('scripts/update-handoff-0.2.1.ps1')) { $content = $content.Replace($startScriptLine, $scriptAddition) }
    return $content
}

$inventory = Get-Content -LiteralPath $inventoryPath -Raw
$inventory = Update-InventoryText $inventory
Set-Content -LiteralPath $inventoryPath -Value $inventory -Encoding utf8

$master = Get-Content -LiteralPath $masterPath -Raw
if (-not $master.Contains('v0.2.1 - 30 December 2026')) {
    $master = [regex]::Replace($master, '(?m)^Version: 0\.2\.0$', 'Version: 0.2.1', 1)
    $master = [regex]::Replace($master, '(?m)^Status: .*$', 'Status: Local Windows setup and dashboard/backend startup verified by the user; responsive UI patch prepared, pending local production-build and browser-width verification.', 1)

    $master = $master.Replace('v0.2.0 - 30 December 2026', "v0.2.0 - 30 December 2026`r`n`r`nv0.2.1 - 30 December 2026`r`n- Added responsive dashboard layout rules for compact desktop, tablet and mobile widths.`r`n- Added shrink-safe grid/input rules, long-text wrapping and isolated horizontal scrolling for wide tables.`r`n- Kept backend, data schema, strategy logic, risk gates and paper/live execution boundaries unchanged.`r`n- User confirmed local setup and both services start; production build and visual responsive checks remain pending.")

    $master = Update-InventoryText $master
    $master += @'

25. BUILD 0.1.1 — RESPONSIVE DASHBOARD UPDATE
======================================================================
- Added apps/dashboard/src/responsive.css and imported it after styles.css.
- Added breakpoints at 1120px, 820px and 560px.
- Desktop retains its sidebar layout; tablet/small laptop switches to a
  single-column shell with horizontally scrollable navigation; mobile uses
  one-column cards/forms and a stacked hero.
- Wide tables remain readable inside their own horizontal scroll containers;
  text and form controls can shrink/wrap without pushing the whole page wider.
- Added docs/RESPONSIVE_UI.md and refreshed the inventory counts/file list.
- No API, database, strategy, risk or paper-execution logic changed.
- CSS was statically reviewed. The Windows Vite production build and visual
  browser verification are still required after applying the update.
END OF BUILD 0.1.1 UPDATE
'@
}
Set-Content -LiteralPath $masterPath -Value $master -Encoding utf8

$appPath = Join-Path $root 'apps\dashboard\src\App.tsx'
if (-not (Test-Path -LiteralPath $appPath)) { throw "Dashboard component was not found: $appPath" }
$app = Get-Content -LiteralPath $appPath -Raw
$app = $app.Replace('LOCAL QUANT OPERATIONS / BUILD 0.1.0', 'NEXORA OPERATIONS / BUILD 0.1.1')
$app = $app.Replace('<div className="brand-mark">M<span>Q</span></div>', '<div className="brand-mark">N<span>X</span></div>')
$app = $app.Replace('MARKET / QUANT', 'NEXORA')
$app = $app.Replace('MULTI-MARKET / ', 'NEXORA / ')
$app = $app.Replace('© MULTI-MARKET QUANT', '© NEXORA')
$app = $app.Replace('BUILD 0.1.0 · PAPER ONLY', 'BUILD 0.1.1 · PAPER ONLY')
Set-Content -LiteralPath $appPath -Value $app -Encoding utf8

Write-Host 'Project handoff, dashboard branding and file inventory updated to 0.2.1 / build 0.1.1.' -ForegroundColor Green
