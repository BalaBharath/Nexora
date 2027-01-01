# Nexora Builds 4.9.0–5.1.0 — Research foundation

## Baseline and intent

Baseline: Nexora `main` at `6748f0017aeda3cad65d7221bd6e352641849074` (Builds 4.4.0–4.8.0).

This coordinated release adds a provider-readiness inventory, a five-year chronological research protocol, a common quote/provenance contract, and a research-only multi-timeframe council aggregator. It does not download market data, train/freeze strategy parameters, or create paper/broker orders.

## Build 4.9.0 — Provider readiness and provenance contract

- Adds `GET /api/research-protocol/provider-readiness`.
- Reports local setup flags and key-presence state without returning credential values.
- Separates `configured`, `connection_tested`, `credentials_verified` and `data_received`.
- MT5 remains an optional broker-specific read-only quote source.
- Dukascopy S3 remains disabled unless the existing local gates are enabled; AWS credentials, data rights and Requester Pays charges are not verified by this local inventory.
- GDELT DOC/GKG are shown as no-key-required but not tested. FRED/ALFRED only reports whether the local API key is present.
- Adds `normalize_market_event` and `assert_single_source_stream` for a stable provider/broker-scoped event contract.
- `source_available_at`, `public_available_at`, and Nexora `observed_at` remain separate. Public-information replay requires a real, timezone-aware `public_available_at`; no timestamp is inferred.
- No secret value is returned and no provider connection or request is made by the readiness endpoint.

## Build 5.0.0 — Five-year 2+3 validation protocol

- Adds `GET /api/research-protocol/five-year-plan?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`.
- Requires at least five calendar years.
- Years 1–2 are the development window.
- The test window starts on the exact second anniversary (the beginning of year 3) and continues through the inclusive selected end date.
- Date partitions do not overlap. API response includes inclusive end dates and the matching exclusive boundary.
- Out-of-sample tuning is prohibited. Changing code/parameters after observing the test invalidates that test period for the changed algorithm version.
- The plan declares 7 pairs × 7 timeframes = 49 required pair/timeframe series.
- A plan is only a plan; it does not verify actual data coverage, source rights, historical availability or strategy performance.

## Build 5.1.0 — Multi-timeframe opportunity confluence

- Adds `POST /api/research-protocol/multi-timeframe-confluence`.
- Default scope: 5m, 15m, 1h and 4h.
- Reuses the existing deterministic strategy council. A candidate must qualify on at least two timeframes, including a higher timeframe (1h, 4h or 1d), before it is labelled `CONFLUENT_FOR_RISK_REVIEW`.
- Different provider/broker streams are rejected rather than blended.
- The result ranks only by support count and existing rule strength; it is not a probability, expected return, or profitability estimate.
- A confluence result still requires separate portfolio-risk approval. This endpoint does not submit, open, close or modify orders.
- No active source, stale/incomplete bars, or missing signals correctly produce `NO_ACTIVE_SOURCE` or `NO_TRADE`.

## The agreed five-year operating sequence

1. Complete the software architecture, adapters, algorithm modules, interfaces, risk controls and automated fixture tests first. Fixtures verify software behaviour only; they are never performance evidence.
2. Configure each data provider locally. Verify credentials, terms, connectivity and a small sample separately. Do not interpret a set API key as a working feed.
3. Acquire the five-year market/news/macro history in bounded, resumable jobs. Keep raw source data, normalized data, derived bars, source identity, revisions, checksums and gap reports.
4. Audit the entire requested scope: all seven Forex pairs, all seven supported timeframes, the full date range and the chosen providers. Weekend closures, holidays, provider outages, missing manifests, no-tick days and corrupt files must remain distinct. Never synthesize missing history to make coverage appear complete.
5. Develop and tune algorithms only on years 1–2. Keep an exact code/parameter/configuration hash and data snapshot identity.
6. Freeze an algorithm version before the year-3 boundary. Run years 3–5 chronologically as untouched out-of-sample evidence. Do not tune against those results.
7. Review costs (bid/ask spread, commissions, slippage and any applicable financing), drawdown, sample size, stability across pairs/regimes, data gaps, timestamp leakage, and rejected/no-trade decisions.
8. Only after the historical gates pass, begin explicitly armed Live-Paper testing. Validate live feed continuity, order lifecycle, simulated fills, protective levels, risk limits, persistence, restart recovery and discrepancies between historical and live data.
9. Live-Real remains locked. Any future decision requires separate review of broker/venue eligibility, applicable Indian rules, contractual data rights, execution safety and full risk controls.

## Key implementation notes

- No new Python dependency.
- No bulk data acquisition.
- No migration or modification of existing archive contents.
- The provider-readiness endpoint does not contact providers.
- `LIVE_TRADING_ENABLED` remains hard-disabled.
- Runtime `.data`, `.env`, `.venv`, credentials, local databases, downloaded market files and `node_modules` are excluded from this overlay.
