# Forex provider adapters — Build 0.6.0

The provider capability matrix is `forex-provider-matrix.json`. Providers are separated from the normalized event/archive model. No provider is treated as a global spot-FX source.

## Dukascopy S3 historical adapter

- Bucket: `cfg-public-proper-wallaby`
- Region: `eu-west-1`
- Billing: Requester Pays. S3 LIST/GET requests and data transfer may be billed to the requester; verify current AWS rates before use.
- Credential resolution: boto3 standard AWS credential chain; optional `AWS_PROFILE`. Secrets are not stored in Nexora.
- Current documented object key: `<PAIR>/<YEAR>/<ZERO_INDEXED_MONTH>/<DAY>_ticks.bi5`.
- Current documented payload: raw LZMA, 20-byte big-endian records `>IIIff`: milliseconds from UTC midnight, ask price integer, bid price integer, ask volume float32, bid volume float32.
- Price divisors used for the seven active pairs: 1,000 when quote currency is JPY; 100,000 otherwise. Confirmed against the current provider export guide; do not extend to another instrument without checking its point value.
- Volumes are preserved as `ask_volume_millions` / `bid_volume_millions`. They are source quote-volume fields, not market-book depth and not an exchange-wide traded-volume total.

The adapter is disabled by default. Before use, review current data-use terms, AWS Requester Pays costs and rights for local archival/model research. Both `.env` acknowledgements and explicit CLI acknowledgements are required. No automated request is made at application startup.

## Other planned adapters

- MT5 broker terminal: live quote/tick and broker-exposed market book, only after broker selection and jurisdiction/product eligibility checks.
- FRED: selected macroeconomic time series; API key setup remains future work.
- GDELT: news/event discovery; original publisher/source rights and primary-source verification remain required.
- Twelve Data remains optional and is not the primary production backbone.

## Adapter requirements

Every adapter must declare supported pairs, data types, history range/resolution, live transports, book depth, rate limits, authentication model, licence/use restrictions, timezone semantics, sequence/watermark behaviour, reconnect/recovery support and cost. Keep raw source events immutable. Normalize without losing provider identity. Missing quantities/depth remain null. Never merge unrelated OTC quotes or book quantities and label them as a global book.
