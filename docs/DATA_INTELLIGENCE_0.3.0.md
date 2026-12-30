# Data Intelligence — Build 0.3.0

## API

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/data/catalog` | Lists stored symbol/timeframe datasets and summary totals. |
| `GET` | `/api/data/imports?limit=50` | Lists recent CSV import provenance records. Limit is clamped to 1–200. |
| `GET` | `/api/data/quality?symbol=EURUSD&timeframe=1h` | Returns read-only OHLC and potential-gap diagnostics. |
| `POST` | `/api/data/resample?symbol=EURUSD&source_timeframe=1h&target_timeframe=4h` | Derives complete lower-to-higher intraday bars. |

## Catalogue

Catalogue data is read from the existing `bars` and `data_imports` tables. It includes symbol, timeframe, bar count, first/last timestamps, distinct stored source count, import-batch count and latest import time. No schema migration is required.

## Quality report

The quality endpoint returns:

- Row count and observed first/last timestamp.
- Stored OHLC integrity failures (non-finite/non-positive prices, negative volume or invalid high/low relationships).
- Off-grid timestamp transitions for the selected timeframe.
- Potential missing intervals, gap segments and a bounded list of example gaps.
- An estimated completeness percentage and the exact calendar assumption used.

The gap calculation excludes full Saturday/Sunday intervals using a UTC weekday approximation. It does not model public holidays, Sunday-open windows, provider-specific session cutoffs, broker sessions or daylight-saving shifts. It is not evidence of a provider outage and never modifies stored rows.

## Resampling contract

- Source and target must be configured timeframes, and the target must be a larger exact multiple.
- Both source and target must be intraday. Daily resampling is deliberately rejected until a provider/session calendar exists.
- The target timeframe must be empty. The engine refuses to mix native imported bars with derived bars.
- Each output bucket must contain the complete expected number of UTC-aligned source bars.
- OHLC aggregation uses first open, maximum high, minimum low and last close; volume is summed.
- Derived bars use `source=resample:<source timeframe>` and `quality=DERIVED`.
- Incomplete buckets are skipped and counted. If no complete bucket exists, the request fails without writing bars.
- The operation records an observation event and reports that no live data was used.

## Operational notes

The endpoint is local research data manipulation only. Do not interpret it as a live data collector, provider gap-fill mechanism or trading signal. Preserve `.data` to retain the local SQLite database and archived raw CSV files.
