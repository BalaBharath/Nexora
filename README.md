# Nexora — Forex Research and Autonomous Trading Platform

**Current release:** Build 0.5.0 — Forex-only scope alignment.  
**User model:** One private user.  
**Execution safety:** Historical paper is available; live paper waits for a verified feed; live-real execution remains disabled.

## Active market universe

Nexora currently includes these seven major currency pairs only:

- EUR/USD
- GBP/USD
- USD/JPY
- AUD/USD
- USD/CAD
- USD/CHF
- NZD/USD

Gold, Indian exchange instruments, crypto, global equities, indices and other commodities are outside the active scope. Existing legacy database rows are retained for audit/history but are excluded from the active instrument registry, coverage and Data Hub catalogue.

## Forex-specific data principles

Spot Forex is an over-the-counter market. Quotes and available market-book depth are specific to a broker, liquidity source or venue. Nexora must preserve provider and source identity; it must not present one broker's book as a consolidated global order book or add quantities from unrelated feeds.

The normalized data model must distinguish exchange/source event time from local receive time and retain the original provider payload. Bid/ask values and bid/ask quantities are optional fields: missing provider fields remain missing, never fabricated. Live quote capture and historical order-book reconstruction are not implemented by this release.

## Provider direction

`data/providers/forex-provider-matrix.json` records the planned provider roles and their current connection state. The present release does **not** contain working Dukascopy or MT5 adapters.

- **Historical research candidate:** Dukascopy downloadable bid/ask tick and candle history, subject to availability, reuse terms and format validation.
- **Live Forex feed candidate:** a broker's MetaTrader 5 terminal connection. MT5 is a terminal/API, not a consolidated liquidity source; the selected broker determines the quotes and depth exposed.
- **Optional macro/news sources:** FRED for selected macroeconomic time series and GDELT for news discovery. These remain unconnected.
- Twelve Data is not the primary or required source. Its free tier is not treated as production capacity.

Provider selection is a capability decision, not a hard dependency. No API key, broker login or password belongs in source control or chat. Store credentials only in the local `.env` file or a secure secret store.

## Architecture

`Provider adapters → Market Data Gateway → Validation / Normalization → Raw Archive + Feature Store → Forex Intelligence → Strategy Pool → Opportunity Competition → Independent Risk Governor → Paper / approved execution adapter`

The codebase remains a lightweight modular monolith (FastAPI, SQLite, local `.data` archive and React/Vite dashboard). Store historical files as immutable raw inputs and use compressed columnar storage for large future tick archives. Do not load years of tick data into memory on the current 8 GB machine.

## Windows setup

From `D:\Project - S`:

```powershell
python scripts\apply-build-0.5.0.py
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\run-tests.ps1
```

The backend and dashboard launchers remain `scripts\run-backend.ps1` and `scripts\run-dashboard.ps1`. API docs are at `http://127.0.0.1:8000/docs`; dashboard at `http://127.0.0.1:5173`.

## Current implementation status

Implemented: Forex-only instrument registry, historical OHLC CSV import, local archive and quality diagnostics, seven-pair currency strength and return correlations, baseline EMA/RSI research, historical-paper summary replay, agent trace catalogue and safe single-page dashboard.

Not connected: live Forex streaming, historical provider download automation, bid/ask tick archive, broker market-book capture, quote/depth recovery, authoritative Forex session calendar, provider failover, news/macro ingestion and real execution. These are not implied by the provider plan.

Synthetic demo CSV files are software fixtures only. They are not market history and must not be used to evaluate strategy performance. No profitability claim is made by any current strategy or report.

## Preserve local data and credentials

Keep `.data` and `.env` during updates. This release updater does not modify either. Legacy non-Forex rows are not deleted; the active Forex registry simply stops exposing them. Never commit `.env`, API tokens, broker passwords, terminal session files or local account data.
