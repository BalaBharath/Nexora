# Nexora Build 4.8.0 — Expanded Live Timeframes

## Scope
Adds completed live quote-bar and research-intelligence support for:
- 30m
- 4h
- 1d

The existing 1m, 5m, 15m and 1h intervals remain. The live recorder continues
to auto-build 1m bars; larger intervals are built explicitly from already
recorded live ticks using the timeframe selector in the dashboard.

## Bounded processing
The live builder accepts up to 259,200 lookback minutes (180 days) and retains
the existing 50,000-row per-pair query bound. Larger bars are only built from
completed UTC buckets; an open candle is not presented as completed.

## Warm-up and interpretation
The read-only intelligence engine requires at least 50 structurally valid
completed bars. A 4h or 1d view can therefore remain WARMING_UP until enough
live capture history exists. The manual three-year historical archive is a
separate dataset and is not silently mixed into the active MT5 quote stream.

## Safety
No provider calls or historical downloads are added. Tick source provenance
remains provider/broker scoped. All candidates remain RESEARCH_ONLY and cannot
create paper positions. Real broker execution remains hard-disabled.

## Apply
Extract into the project root and run:
`.\.venv\Scripts\python.exe .\scripts\apply-build-4.8.0.py`

Focused test:
`.\.venv\Scripts\python.exe -m pytest tests\test_live_timeframes.py -q`

Then run:
`.\scripts\run-tests.ps1`
