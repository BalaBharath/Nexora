NEXORA BUILD 0.4.0 — TYPESCRIPT BUILD HOTFIX

This hotfix replaces only apps/dashboard/src/App.tsx. It makes the availableSymbols useMemo explicitly return string[], fixing the TypeScript unknown[] errors reported by npm run build.

Apply: extract this ZIP directly into D:\Project - S and replace the existing file when prompted. Then run from the project root:

  .\scripts\run-tests.ps1

The hotfix does not touch .data, .env, the SQLite database, or backend source.
