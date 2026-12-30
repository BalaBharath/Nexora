# Dashboard icon fix — build 0.1.2

The previous navigation represented icons with Unicode text characters. Their appearance depended on font fallback and file/text encoding, which could show corrupted symbols in the sidebar and action row.

Build 0.1.2 replaces that icon map with one dependency-free React component, `UiIcon`, that renders inline SVG paths. This avoids installing an icon package and avoids relying on font glyphs for interface controls.

The patch also replaces the agent-tree and empty-state marks with CSS shapes, removes decorative glyphs from the refresh/status/trace UI, and changes the browser tab title to `Nexora - Control Room`. It retains the responsive CSS layer from build 0.1.1.

## Apply

From `D:\Project - S`:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\fix-dashboard-icons.ps1
cd apps\dashboard
npm run build
cd ..\..
```

Refresh `http://127.0.0.1:5173` after a successful build. Confirm that all ten sidebar icons render as consistent SVG line icons, the top simulation badge and refresh action are clean, and the browser tab says Nexora.

The patch does not change the API, database, imported data, strategy logic, risk gates, paper ledger or live-execution restrictions. Keep `.data` in place. The production build and visual check must be confirmed on the user's Windows machine after applying the patch.
