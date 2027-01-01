# Nexora Build 4.7.0 — Live Quote Microstructure

## Scope
Adds `GET /api/live-market/microstructure?window_seconds=300` and a live
dashboard view of observed midpoint movement, quote-update rate, spread,
range, realised per-update volatility and observed quote gaps.

## Correct interpretation
Uptick/downtick counts compare successive midpoint quote updates. They are
NOT buyer/seller trade flow, order-book imbalance, executed volume, or a
directional probability. The MT5 history API is polled and may omit updates
between polling calls.

## Safety
- Reads only the active provider/broker rows in `live_ticks`.
- No network request, provider key, archive write or historical download.
- The view cannot create or close paper orders.
- Real broker execution remains hard-disabled.

## Apply
Extract into the project root and run:
`.\.venv\Scripts\python.exe .\scripts\apply-build-4.7.0.py`

Focused test:
`.\.venv\Scripts\python.exe -m pytest tests\test_live_microstructure.py -q`

Then run:
`.\scripts\run-tests.ps1`
