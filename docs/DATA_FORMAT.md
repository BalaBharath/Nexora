# Data and archive contract

## OHLC CSV

Required header: `timestamp,open,high,low,close`; optional `volume`, `symbol`, `timeframe`, `source`. Supply the instrument and timeframe in the import form/API parameters. Timestamp may include an offset; an offset-free timestamp is treated as UTC. The importer requires positive OHLC values, non-negative volume, consistent high/low relationships, unique timestamps and at least two bars. It validates the full upload before committing. Existing duplicate database keys are ignored.

## Event records

Each event stores a stable de-duplication key, event type, optional symbol, `event_time`, `observed_at`, source, severity and JSON payload. Use source names that identify the original publisher/provider or manual entry. Do not label an event as verified unless it has actually been checked against its primary source.

## Stream recovery metadata

A watermark is `(stream_id, last_event_time, last_sequence, updated_at)`. A checkpoint stores component, serialized state, code version and optional data watermark. These are primitives for restart-safe ingestion; this build does not yet run an always-on feed collector or provider-specific backfill.

## Runtime data

SQLite file: `.data/quant_local.sqlite3` (plus SQLite `-wal`/`-shm` while active). Keep the whole `.data` folder when updating source code if you want to preserve your local history. It is not included in the update ZIP. Imported CSV originals should be kept separately by the user; imported bars are copied into SQLite.
