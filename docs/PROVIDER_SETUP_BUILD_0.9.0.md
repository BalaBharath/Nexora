# Build 0.9.0 provider setup

## GDELT DOC 2.0

No API key is required. Use the News and Macro Intelligence panel to run a bounded recent search (maximum 250 article results). The DOC API covers approximately the latest three months; it is not the older bulk archive. It returns article metadata, not a licensed full text archive. Nexora stores URL/title/domain and GDELT first-seen timestamp only. The `seendate` time is used as `source_available_at`, not `published_at` or `public_available_at`.

For older news metadata, Build 0.9.0 includes a bounded GKG 2.1 daily archive importer. Start with one historical day and use plan-only first:

```powershell
.\.venv\Scripts\python.exe scripts\import-gdelt-gkg.py --start-date 2025-01-01 --end-date 2025-01-01 --plan-only
.\.venv\Scripts\python.exe scripts\import-gdelt-gkg.py --start-date 2025-01-01 --end-date 2025-01-01
```

The importer is explicit CLI-only and caps each run at seven dates, 50 MB compressed and 500 MB uncompressed per day, 250,000 scanned rows and 1,000 relevant facts per day. It retains source ZIP files under `.data/news/gdelt_gkg/raw/`. It preserves non-zero `V2.1DATE` as the source-reported publisher publication timestamp and uses it for `published_at` and `public_available_at`. A zero/unknown publication time remains unavailable to strict public replay. The `GKGRECORDID` batch timestamp is retained only as provenance; it is not treated as source availability or proof Nexora observed the record. The `event_time` field uses the publication timestamp as a documented proxy when present, not as the underlying real-world event occurrence time. Only relevant WEB article metadata is stored; publisher full text is not downloaded. Truncation/missing days are flagged in the result. Do not attempt to download the entire multi-terabyte GDELT historical corpus.

## FRED / ALFRED

1. Create a free FRED API key on the official FRED API registration page: https://fred.stlouisfed.org/docs/api/api_key.html
2. Add this line to the existing local `D:\Project - S\.env` (do not commit `.env`):

   `NEXORA_FRED_API_KEY=YOUR_KEY_HERE`

3. Restart the Nexora backend. The dashboard's provider status should show FRED configured.
4. Select a series and observation date range; run the sync explicitly.

The adapter requests FRED series metadata and ALFRED `series/observations` with `output_type=3`, which returns new and revised observations by vintage date. See official docs:

- https://fred.stlouisfed.org/docs/api/fred/series_observations.html
- https://fred.stlouisfed.org/docs/api/fred/realtime_period.html

A vintage date is a date, not a reliable intraday release timestamp. Nexora uses 23:59:59 UTC on that date as a conservative source-availability boundary. It does not mark that value as verified public publication time. Forecast/consensus values are not supplied by this FRED observations connector.

Starter series: `CPIAUCSL`, `CPILFESL`, `PCEPI`, `UNRATE`, `PAYEMS`, `FEDFUNDS`, `GDPC1`. Check the official series metadata before interpreting units, seasonal adjustment or economic meaning.

## ECB and other central banks

Use the timestamped calendar CSV importer for ECB/Eurostat, Bank of England, Bank of Japan, Reserve Bank of Australia, Bank of Canada, Swiss National Bank and Reserve Bank of New Zealand in this release. Do not set `public_available_at` based only on the observation period or a current dataset-updated timestamp. Use the original release timestamp if the source documents it; otherwise use `source_available_at` only when the provider's actual availability is supportable, or leave it blank.

## Key and data handling

- Never paste an API key into this chat, frontend code, a CSV, a README or a commit.
- `.env` is local and excluded from the release ZIP.
- API status endpoints reveal only whether a key is configured, never the key value.
- Each manual sync creates a local append-only audit entry. No polling/scheduler is enabled.
- Review provider terms before any redistribution, commercial use or bulk archive download.
