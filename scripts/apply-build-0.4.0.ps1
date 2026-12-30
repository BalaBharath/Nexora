$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$utf8 = New-Object -TypeName System.Text.UTF8Encoding -ArgumentList $false

$masterPath = Join-Path $root 'Everything about project\Everythign about Project.txt'
if (Test-Path -LiteralPath $masterPath) {
    $master = [System.IO.File]::ReadAllText($masterPath)
    $master = [regex]::new('(?m)^Version:.*$').Replace($master, 'Version: 0.4.0', 1)
    $master = [regex]::new('(?m)^Status:.*$').Replace($master, 'Status: Build 0.4.0 adds the single-page mode-aware dashboard, read-only Intelligence observatory and multi-market historical-paper replay over locally archived OHLC bars. Live feeds and real execution remain unconnected/disabled.', 1)
    if (-not $master.Contains('BUILD 0.4.0 - SINGLE-PAGE AUTOMATION AND HISTORICAL PAPER')) {
        $master += @'

======================================================================
BUILD 0.4.0 - SINGLE-PAGE AUTOMATION AND HISTORICAL PAPER
======================================================================

Date: 30 December 2026

Dashboard changes:
- Persistent sidebar removed. Top-left Menu opens a modal navigation panel
  over a dimmed and blurred background. Escape closes the panel.
- Header contains Menu, three mode selectors and Logout.
- Modes: Live-Real (locked), Live-Paper (paused until live data is
  connected), and Historical-Paper (enabled for archived data replay).
- Intelligence workspace is a read-only observatory for the existing
  hierarchy, implementation states and recorded runtime traces.
- Logout is only a UI affordance in this local build. Authentication is
  not implemented; no session is falsely reported as closed.

Historical paper implementation:
- POST /api/historical-paper/run replays selected stored symbols over a
  selected timeframe and inclusive UTC date range.
- The simulation currently supports the baseline EMA trend and RSI
  reversion strategies only. It requires at least 60 bars per processed
  symbol, uses previous completed-bar signals and next-bar-open simulated
  fills, and closes a remaining position at the final stored close.
- Each selected market receives an equal sub-account. A symbol with
  insufficient data is skipped and its capital allocation remains cash.
- User-entered cost and slippage assumptions are applied on entry and exit.
- Aggregate P&L, costs, ending capital and trade counts are stored in the
  existing backtest history table. Individual order details are not returned
  by this endpoint and are not shown in the UI.
- Amounts are abstract simulation units. Contract multipliers, lot sizes,
  currency conversion, taxes, financing and broker margin are not modeled.

Important status:
- No external market-data, news, MT5, Indian broker or exchange adapter is
  connected by this release.
- Live-Paper waits for a verified live feed. Live-Real remains disabled;
  no broker order endpoint or account credential integration is present.
- The Intelligence page observes implemented/prototype/future modules;
  it does not claim that every listed module is an autonomous running bot.

Local verification performed during package preparation:
- Python syntax compilation completed for the new service, request schema
  and API routes.
- TypeScript/TSX transpile syntax check completed for the replacement app.
- The historical service was smoke-tested against an isolated temporary
  SQLite fixture and summary/history persistence worked. A full run against
  the user's project environment and full frontend production build remain
  to be executed locally with scripts/run-tests.ps1 and npm run build.

Apply:
  Extract the Build 0.4.0 overlay into D:\Project - S, then run
  scripts\apply-build-0.4.0.ps1 from PowerShell. Preserve .data and .env.
'@
    }
    [System.IO.File]::WriteAllText($masterPath, $master, $utf8)
    Write-Host 'Updated master project handoff.' -ForegroundColor Green
} else {
    Write-Warning "Master TXT was not found at: $masterPath. It was not modified."
}

$inventoryPath = Join-Path $root 'docs\FILE_AND_FUNCTION_INVENTORY.md'
if (Test-Path -LiteralPath $inventoryPath) {
    $inventory = [System.IO.File]::ReadAllText($inventoryPath)
    $inventory = [regex]::new('(?m)^- Final distributable ZIP file count.*$').Replace($inventory, '- Final distributable ZIP file count (excluding runtime data/caches): **90** (88 project files + this inventory + the master TXT).', 1)
    $inventory = [regex]::new('(?m)^- Python named function/method definitions:.*$').Replace($inventory, '- Python named function/method definitions: **116** (92 application, 24 tests/fixtures).', 1)
    $inventory = [regex]::new('(?m)^- TypeScript/TSX named function/component definitions:.*$').Replace($inventory, '- TypeScript/TSX named function/component definitions: **25**.', 1)
    $inventory = [regex]::new('(?m)^- Total named function/method definitions:.*$').Replace($inventory, '- Total named function/method definitions: **141**. Anonymous inline JSX/event callbacks are not counted as named definitions.', 1)
    if (-not $inventory.Contains('Build 0.4.0 additions')) {
        $inventory += @'

## Build 0.4.0 additions and replacements

- `apps/dashboard/src/App.tsx` — replaces the persistent-sidebar dashboard with the single-page shell, modal menu, three execution modes, read-only Intelligence view and Historical Paper controls/results.
- `apps/dashboard/src/main.tsx` — loads the new single-page visual layer after the existing style sheets.
- `apps/dashboard/src/single-page.css` — responsive single-page header, mode selector, modal navigation, historical-paper controls, aggregate result cards and observer layouts.
- `apps/api/app/domain/schemas.py` — adds `HistoricalPaperRequest` validation and symbol normalization.
- `apps/api/app/api/routes.py` — adds POST `/historical-paper/run` and GET `/historical-paper/runs`.
- `apps/api/app/services/historical_paper.py` — `_utc_bound` parses inclusive UTC date bounds; `_signal` computes the selected baseline signal from the prior completed bar; `_simulate_symbol` replays one symbol with abstract capital and estimated costs; `run_historical_paper` coordinates multi-symbol replay, aggregates results and persists a summary; `list_historical_paper_runs` returns saved summaries without order details.
- `tests/test_historical_paper.py` — checks insufficient-data rejection, date-window historical replay, summary-only response and saved run history.
- `scripts/apply-build-0.4.0.ps1` — safely updates the master TXT version/status and this inventory after the overlay is extracted.

New named Python definitions: `HistoricalPaperRequest.normalise_symbols`, `historical_paper`, `historical_paper_runs`, `_utc_bound`, `_signal`, `_simulate_symbol`, `run_historical_paper`, `list_historical_paper_runs`, `test_historical_paper_requires_archived_data`, `test_historical_paper_returns_summary_not_order_list`.

Updated `App.tsx` named definitions: `Icon`, `Status`, `PageHeading`, `Metric`, `Empty`, `App`, `refresh`, `closeOnEscape`, `notify`, `perform`, `loadDemo`, `runHistorical`, `selectPage`, `chooseMode`, `renderHistoricalPaper`, `renderLivePaper`, `renderLiveReal`, `renderPage`.
'@
    }
    [System.IO.File]::WriteAllText($inventoryPath, $inventory, $utf8)
    Write-Host 'Updated file/function inventory.' -ForegroundColor Green
} else {
    Write-Warning "Inventory was not found at: $inventoryPath. It was not modified."
}

Write-Host 'Build 0.4.0 documentation update complete. Runtime data and .env were not touched.' -ForegroundColor Cyan
