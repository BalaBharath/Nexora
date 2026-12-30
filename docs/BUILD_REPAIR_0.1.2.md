# Nexora dashboard build repair — 0.1.2

The previous icon patch used a regular expression that stopped at the `>` in the JSX arrow function `onClick={()=>...}`. That split the refresh button's `onClick` handler and left invalid JSX in `apps/dashboard/src/App.tsx`.

This repair script makes the refresh button explicit and valid:

- handler: `onClick={()=>void refresh()}`
- disabled state: `disabled={busy}`
- visual icon: `<UiIcon name="refresh" />`
- label: `Syncing` / `Refresh`

It also replaces the old regex logic inside `scripts/fix-dashboard-icons.ps1` with a full-button replacement that does not mistake the arrow function's `>` for the end of the JSX opening tag. This prevents the same problem if the icon updater is run again.

## Apply

Extract this patch directly into the project root `D:\Project - S`, replacing files if prompted. Then run from PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\repair-dashboard-build-0.1.2.ps1
cd apps\dashboard
npm run build
```

Do not run `scripts/fix-dashboard-icons.ps1` again before applying this repair.

If `npm run build` succeeds, return to the project root and inspect the changed files before committing:

```powershell
cd ..\..
git status
```

Only then commit and push the verified source. This patch does not touch `.data`, the database, API code, strategies, risk controls, paper positions or live execution.
