$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$appPath = Join-Path $root 'apps\dashboard\src\App.tsx'
$stylePath = Join-Path $root 'apps\dashboard\src\styles.css'
$htmlPath = Join-Path $root 'apps\dashboard\index.html'
$masterPath = Join-Path $root 'Everything about project\Everythign about Project.txt'
$inventoryPath = Join-Path $root 'docs\FILE_AND_FUNCTION_INVENTORY.md'
$utf8 = New-Object System.Text.UTF8Encoding($false)

foreach ($path in @($appPath, $stylePath, $htmlPath, $masterPath, $inventoryPath)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Required project file was not found: $path"
    }
}

# Apply the preceding responsive handoff step when the user has not run it yet.
$previousUpdater = Join-Path $PSScriptRoot 'update-handoff-0.2.1.ps1'
if (Test-Path -LiteralPath $previousUpdater) {
    & $previousUpdater
}

$app = [System.IO.File]::ReadAllText($appPath)

# Replace the Unicode icon lookup with one dependency-free SVG icon component.
if (-not $app.Contains('function UiIcon(')) {
    $iconLine = [regex]::Match($app, '(?m)^const icon:Record<Page,string>=.*$')
    if (-not $iconLine.Success) {
        throw 'Could not find the original navigation icon map in App.tsx. No dashboard source was changed.'
    }
    $component = @'
function UiIcon({ name }: { name: Page | 'refresh' | 'arrow-up-right' }) {
  const common = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true as const, focusable: false as const }
  switch (name) {
    case 'Overview': return <svg {...common}><rect x="3" y="3" width="8" height="8" rx="1"/><rect x="13" y="3" width="8" height="5" rx="1"/><rect x="13" y="10" width="8" height="11" rx="1"/><rect x="3" y="13" width="8" height="8" rx="1"/></svg>
    case 'Market Monitor': return <svg {...common}><path d="M3 12h4l3-7 4 14 3-7h4"/></svg>
    case 'Agent Observatory': return <svg {...common}><circle cx="12" cy="5" r="2.5"/><circle cx="5" cy="19" r="2.5"/><circle cx="19" cy="19" r="2.5"/><path d="M11 7.3 6 16.7M13 7.3l5 9.4M7.5 19h9"/></svg>
    case 'Decision Flow': return <svg {...common}><path d="M5 4v5a3 3 0 0 0 3 3h8a3 3 0 0 1 3 3v5M15 17l4 4 4-4"/></svg>
    case 'Opportunity Board': return <svg {...common}><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M12 2v3M22 12h-3"/></svg>
    case 'Portfolio & Risk': return <svg {...common}><path d="M12 3 20 6v5c0 5-3.4 8.4-8 10-4.6-1.6-8-5-8-10V6l8-3Z"/><path d="m9 12 2 2 4-4"/></svg>
    case 'News & Events': return <svg {...common}><rect x="3" y="4" width="18" height="17" rx="2"/><path d="M8 2v4M16 2v4M3 9h18M7 13h4M7 17h7"/></svg>
    case 'Research Lab': return <svg {...common}><path d="M9 3h6M10 3v6l-5.5 9.1A2 2 0 0 0 6.2 21h11.6a2 2 0 0 0 1.7-2.9L14 9V3M8 15h8"/></svg>
    case 'Backtest & Paper': return <svg {...common}><path d="M3 3v18h18M6 15l4-4 3 2 6-7"/><path d="M15 6h4v4"/></svg>
    case 'System Health': return <svg {...common}><path d="M3 12h4l2.2-6 4.2 12 2.2-6H21"/></svg>
    case 'refresh': return <svg {...common}><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.6 9A7 7 0 0 1 18 6l2 6M4 12l2 6a7 7 0 0 0 12.4-3"/></svg>
    case 'arrow-up-right': return <svg {...common}><path d="M7 17 17 7M8 7h9v9"/></svg>
    default: return null
  }
}
'@
    $app = $app.Remove($iconLine.Index, $iconLine.Length).Insert($iconLine.Index, $component.TrimEnd())
}

$app = $app.Replace('{icon[p]}', '<span className="nav-icon"><UiIcon name={p}/></span>')
$app = [regex]::Replace($app, '<div className="empty-mark">[^<]*</div>', '<div className="empty-mark" aria-hidden="true"><span className="empty-ring" /></div>', 1)
$app = [regex]::Replace($app, '<span className="node-mark">\{a\.parent\?.*?</span>', '<span className={`node-mark ${a.parent ? "node-mark-child" : "node-mark-root"}`} aria-hidden="true"><span /></span>', 1)
$app = [regex]::Replace($app, 'Load demo dataset\s*<span>.*?</span>', 'Load demo dataset <UiIcon name="arrow-up-right" />', 1)
$app = [regex]::Replace($app, 'View trace[^<]*</button>', 'View trace</button>', 1)
$canonicalRefreshButton = "<button className=`"refresh`" onClick={()=>void refresh()} disabled={busy}><UiIcon name=`"refresh`" /> {busy?'Syncing':'Refresh'}</button>"
$app = [regex]::Replace($app, '(?s)<button className="refresh"[\s\S]*?</button>', $canonicalRefreshButton, 1)
$app = [regex]::Replace($app, '(<span className="mode-tag">)[^<]*(</span>)', '$1SIMULATION MODE$2', 1)
$app = [regex]::Replace($app, '(<div className="toast">)[^<]*\{toast\}', '$1{toast}', 1)
$errorButtonPattern = "(<button onClick=\{\(\)=>setError\(''\)\}>).*?(</button>)"
$app = [regex]::Replace($app, $errorButtonPattern, '$1Dismiss$2', 1)
$emDash = [string][char]0x2014
$app = $app.Replace("Market scan completed $emDash no orders placed", 'Market scan completed - no orders placed')
$app = $app.Replace('NEXORA OPERATIONS / BUILD 0.1.1', 'NEXORA OPERATIONS / BUILD 0.1.2')
$app = $app.Replace('BUILD 0.1.1 · PAPER ONLY', 'BUILD 0.1.2 · PAPER ONLY')
[System.IO.File]::WriteAllText($appPath, $app, $utf8)

# Append icon layout rules once; no third-party icon package is required.
$styles = [System.IO.File]::ReadAllText($stylePath)
if (-not $styles.Contains('.nav-icon svg')) {
    $iconCss = @'

/* Accessible, encoding-independent dashboard icon system. */
.sidebar nav button .nav-icon{width:18px;height:18px;flex:0 0 18px;display:grid;place-items:center;color:#7d91a6}
.sidebar nav button .nav-icon svg,.refresh svg,.hero-actions button svg{display:block;flex:0 0 auto}
.sidebar nav button.active .nav-icon{color:var(--mint)}
.sidebar nav button:hover .nav-icon{color:var(--mint)}
.refresh{display:inline-flex;align-items:center;gap:7px}
.refresh svg{width:14px;height:14px}
.hero-actions button svg{width:14px;height:14px;margin-left:8px;vertical-align:middle}
.mode-tag::before{content:"";display:inline-block;width:6px;height:6px;margin-right:7px;border-radius:50%;background:var(--mint);box-shadow:0 0 8px #8ce2b4;vertical-align:middle}
.empty-mark{display:grid;place-items:center;width:24px;height:24px}
.empty-ring{width:17px;height:17px;border:1px solid #6d9e87;border-radius:50%;position:relative}
.empty-ring::after{content:"";position:absolute;inset:4px;border:1px solid #6d9e87;border-radius:50%}
.node-mark{width:18px;height:18px;flex:0 0 18px;display:grid;place-items:center;color:#7fc6a2}
.node-mark-root span{width:8px;height:8px;border:1.5px solid currentColor;border-radius:50%;box-shadow:0 0 0 3px #7fc6a222}
.node-mark-child span{width:9px;height:9px;border-left:1.5px solid currentColor;border-bottom:1.5px solid currentColor;transform:translate(2px,-2px)}
'@
    $styles += $iconCss
    [System.IO.File]::WriteAllText($stylePath, $styles, $utf8)
}

# Keep the browser tab title consistent with the dashboard brand.
$html = [System.IO.File]::ReadAllText($htmlPath)
$html = [regex]::Replace($html, '<title>.*?</title>', '<title>Nexora - Control Room</title>', 1)
[System.IO.File]::WriteAllText($htmlPath, $html, $utf8)

# Refresh the existing handoff and inventory; do not create duplicate master files.
function Update-InventoryText([string]$content) {
    $content = $content.Replace('File and function inventory — build 0.1.1', 'File and function inventory — build 0.1.2')
    $content = $content.Replace('**74** (72 project files + this inventory + the master TXT)', '**76** (74 project files + this inventory + the master TXT)')
    $content = $content.Replace('The 72 project-file entries below', 'The 74 project-file entries below')
    $content = $content.Replace('TypeScript/TSX named function/component definitions: **20**', 'TypeScript/TSX named function/component definitions: **21**')
    $content = $content.Replace('Total named function/method definitions: **113**', 'Total named function/method definitions: **114**')
    $content = $content.Replace('`apps/dashboard/src/App.tsx` — Dashboard navigation, overview, monitor, agent tree, decision flow, candidate board, paper/risk, event and research forms.', '`apps/dashboard/src/App.tsx` — Dashboard navigation with inline SVG icons, overview, monitor, agent tree, decision flow, candidate board, paper/risk, event and research forms.')
    $content = $content.Replace('`apps/dashboard/src/styles.css` — Responsive dark operations-console visual system, tables, status indicators and layouts.', '`apps/dashboard/src/styles.css` — Base dark operations-console visual system, tables, status indicators, SVG icon alignment and layout styles.')
    $content = $content.Replace('`apps/dashboard/src/styles.css` — Base dark operations-console visual system, tables, status indicators and desktop layouts.', '`apps/dashboard/src/styles.css` — Base dark operations-console visual system, tables, status indicators, SVG icon alignment and layout styles.')
    $content = $content.Replace('`docs/RESPONSIVE_UI.md` — Documents dashboard breakpoints, reflow behaviour and responsive layout safeguards.', '`docs/RESPONSIVE_UI.md` — Documents dashboard breakpoints, reflow behaviour and responsive layout safeguards.' + "`r`n" + '- `docs/DASHBOARD_ICON_FIX.md` — Documents the dependency-free SVG icon replacement and encoding-safe UI symbols.')
    $content = $content.Replace('`scripts/update-handoff-0.2.1.ps1` — Updates the existing master handoff and file/function inventory for build 0.1.1.', '`scripts/update-handoff-0.2.1.ps1` — Updates the existing master handoff and file/function inventory for build 0.1.1.' + "`r`n" + '- `scripts/fix-dashboard-icons.ps1` — Replaces text glyph icons with SVGs and updates the existing master TXT and inventory for build 0.1.2.')
    $content = $content.Replace('### `apps/dashboard/src/App.tsx` — 18 named definition(s)', '### `apps/dashboard/src/App.tsx` — 19 named definition(s)')
    if (-not $content.Contains('- `UiIcon` — Renders navigation and action icons as inline SVG paths without a third-party icon dependency.')) {
        $content = $content.Replace('- `Empty` — Renders a consistent empty-state prompt for data views.', '- `Empty` — Renders a consistent empty-state prompt for data views.' + "`r`n" + '- `UiIcon` — Renders navigation and action icons as inline SVG paths without a third-party icon dependency.')
    }
    return $content
}

$inventory = [System.IO.File]::ReadAllText($inventoryPath)
$inventory = Update-InventoryText $inventory
[System.IO.File]::WriteAllText($inventoryPath, $inventory, $utf8)

$master = [System.IO.File]::ReadAllText($masterPath)
$master = [regex]::Replace($master, '(?m)^Version: 0\.2\.[01]$', 'Version: 0.2.2', 1)
$master = [regex]::Replace($master, '(?m)^Status: .*$', 'Status: Local Windows backend/dashboard startup verified by the user; responsive layout and SVG icon updates prepared, pending local production-build and visual browser verification.', 1)
$master = Update-InventoryText $master
if (-not $master.Contains('v0.2.2 - 30 December 2026')) {
    $master = $master.Replace('v0.2.1 - 30 December 2026', "v0.2.1 - 30 December 2026`r`n`r`nv0.2.2 - 30 December 2026`r`n- Replaced Unicode text-glyph navigation icons with a dependency-free inline SVG icon component.`r`n- Replaced decorative refresh, status, empty-state and agent-tree glyphs with SVG/CSS marks or plain text to prevent encoding artefacts.`r`n- Updated the browser tab title to Nexora - Control Room and the dashboard build label to 0.1.2.`r`n- Retained the responsive layout stylesheet and tablet/mobile reflow behaviour from build 0.1.1.`r`n- No API, database, market-data, strategy, risk, paper-order or live-execution logic changed.`r`n- Local TypeScript production build and browser visual verification remain to be run after applying this update.")
    $master += @'

26. BUILD 0.1.2 - SIDEBAR ICON AND UI GLYPH FIX
======================================================================
- Replaced the Unicode character icon map in App.tsx with the UiIcon React
  component, which renders navigation/action icons as inline SVG paths.
- Replaced the empty-state mark and agent hierarchy marks with CSS shapes.
- Removed decorative text glyphs from the refresh button, simulation badge,
  toast and trace action so they cannot display as corrupted character strings.
- Updated the browser tab title and visible build label to Nexora / 0.1.2.
- Kept the responsive.css layer and its tablet/mobile breakpoints.
- No backend, database, data-ingestion, strategy, risk or paper execution code
  was changed. Live execution remains unavailable in this build.
- Static source patch only. The user's Windows Vite build and browser check
  must be run after extraction; do not mark them as passed beforehand.
END OF BUILD 0.1.2 UPDATE
'@
}
[System.IO.File]::WriteAllText($masterPath, $master, $utf8)

Write-Host 'Nexora dashboard icon fix applied. Next run npm run build in apps\dashboard.' -ForegroundColor Green
