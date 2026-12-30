# Forex data and archive contract — Build 0.5.0

## Current OHLC CSV import

Required header: `timestamp,open,high,low,close`; optional `volume`, `symbol`, `timeframe`, `source`. The instrument and timeframe are supplied separately. Offset-free timestamps are interpreted as UTC. Prices must be positive, volume non-negative, high/low consistent, timestamps unique and at least two bars must be present. Imports are validated before storage and raw CSVs are retained under `.data/raw_imports/`.

## Planned quote/tick event contract

Future provider adapters must preserve at least:

- `instrument_id`, `provider_id`, `broker_or_venue_id`, `source_symbol`;
- `event_type` (`QUOTE`, `TRADE`, `BOOK_SNAPSHOT`, `BOOK_DELTA`);
- `source_event_time` and `received_at` in UTC;
- source `sequence` / update ID when supplied;
- `bid`, `ask`, `bid_size`, `ask_size` when supplied;
- `trade_price`, `trade_size`, `trade_side` when supplied;
- `book_level`, `book_action` and source-specific level fields when supplied;
- `raw_payload_reference`, schema version and validation state.

Do not invent missing bid/ask size, trade volume, aggressor side, sequence numbers or market depth. Keep source-specific raw payloads for audit and re-normalisation.

## Forex market-data identity

A pair such as EURUSD is a normalized research instrument, not a globally fungible order book. Provider/broker/venue is part of the data identity. Do not silently blend prices, volumes or book quantities across feeds. If comparing feeds, retain both source observations and write a separate reconciliation result.

## Events and recovery

Event records keep stable de-duplication keys, event type, optional pair, event time, observed time, source, severity and JSON payload. Watermarks/checkpoints must include stream ID, provider, pair, source sequence/time and component version. Gap-fill must use provider history only when the provider exposes it; otherwise record an unrecoverable gap.

## Runtime data

SQLite database: `.data/quant_local.sqlite3`. Keep the entire `.data` folder when updating source code. Historical raw files, tick archives and credentials are not included in source ZIPs.
