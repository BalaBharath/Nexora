# Forex data and archive contract — Build 0.6.0

## Current OHLC CSV import

Required header: `timestamp,open,high,low,close`; optional `volume`. The instrument and timeframe are supplied separately. Offset-free timestamps are interpreted as UTC. Prices must be positive, volume non-negative, high/low consistent, timestamps unique and at least two bars must be present. Raw CSVs are retained under `.data/raw_imports/`.

## Dukascopy daily BI5 source

The current S3 export documentation describes one daily object per pair at `<PAIR>/<YYYY>/<MM0>/<DD>_ticks.bi5`, where `MM0` is zero-indexed. The decompressed record is 20 bytes, big-endian: `uint32` milliseconds since UTC midnight, `uint32` ask price, `uint32` bid price, `float32` ask volume and `float32` bid volume. JPY quote pairs use point divisor 1,000; other active major pairs use 100,000. This interpretation applies only to the current documented daily S3 layout; legacy hourly files must not be assumed to share its time base.

## Normalized Parquet schema

- `provider_id`: provider/source identifier (`dukascopy_s3`).
- `symbol`: normalized six-letter research pair.
- `normalizer_version`: version of Nexora's tick normalization contract.
- `price_divisor`: the exact raw-price scaling divisor applied to this pair (1,000 for JPY quote pairs; 100,000 otherwise in this scope).
- `session_date`: UTC calendar date represented by the provider object.
- `event_ts_ms`: UTC Unix epoch milliseconds.
- `bid`, `ask`: normalized price values after pair-specific point scaling.
- `ask_volume_millions`, `bid_volume_millions`: original float32 values in millions of base currency units; no volume unit conversion or depth inference is performed.
- `record_index`: zero-based record order in the original day file; this is not a provider sequence ID.
- `validation_status`: `VALID`, `INVALID_TIMESTAMP`, `OUT_OF_ORDER`, `INVALID_PRICE`, `INVALID_CROSSED_QUOTE` or `INVALID_VOLUME`.

Invalid but parseable records remain in Parquet with a validation status, so the archive is auditable and losses are not silent. Analytical consumers must filter to `VALID` unless a specific validation study says otherwise.

## Storage and lineage

- Raw compressed objects: `.data/raw_ticks/dukascopy_s3/<PAIR>/<YYYY>/<MM>/<DD>_ticks.bi5`.
- Parquet day partitions: `.data/ticks/provider=dukascopy_s3/symbol=<PAIR>/year=<YYYY>/month=<MM>/day=<DD>/part-00000.parquet`.
- SQLite manifest: `historical_tick_days`, one row per provider/pair/day, with source key, raw/parquet checksums, ETag, byte size, row counts, timestamp range, status and error.
- Temporary downloads and Parquet files use `.part` suffix and are atomically renamed after a complete write.

A missing S3 key is recorded as `NO_DATA`, not a failed day. A decoded file with zero records is `NO_TICKS`. An interrupted or invalid download/decode is `FAILED`; any fully downloaded raw file is retained for a later decode retry. A day marked `COMPLETE` is skipped on rerun only when both raw and Parquet files still exist and are non-empty.

## Source identity and OTC rules

A pair such as EURUSD is a normalized research instrument, not a globally fungible order book. Provider/broker/venue is part of the data identity. Do not silently blend prices, volumes or book quantities across feeds. Dukascopy quote-volume fields are not historical L2 depth.
