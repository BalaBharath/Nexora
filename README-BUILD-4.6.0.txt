# Nexora Build 4.6.0 — Live Feed Health

## Scope
Adds `GET /api/live-market/feed-health` and a dashboard monitor for the active
MT5 broker source across the seven configured Forex pairs.

The monitor reports per-pair last quote age, tick counts over one and five
minutes, invalid recent ticks, observed tick gaps and spread in basis points.
A stale quote is described as `STALE_OR_MARKET_CLOSED` because a closed market
and an inactive provider can both produce no quote updates.

## Safety and semantics
- Reads the existing `live_ticks` and recorder state only.
- Does not connect to MT5, request quotes, download history or write archive data.
- Does not combine sources or claim consolidated Forex coverage.
- Does not equate quote ticks with traded volume or complete market activity.
- Real broker execution remains hard-disabled.

## Apply
Extract the ZIP into the Nexora project root, then run:
`.\.venv\Scripts\python.exe .\scripts\apply-build-4.6.0.py`

Test:
`.\.venv\Scripts\python.exe -m pytest tests\test_live_feed_health.py -q`

Full validation:
`.\scripts\run-tests.ps1`
