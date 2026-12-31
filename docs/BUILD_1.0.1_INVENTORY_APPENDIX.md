NEXORA BUILD 1.0.1 FILE / FUNCTION INVENTORY APPENDIX
====================================================

Release change set: 13 overlay files, including 6 runtime/source files,
1 updater, 3 release documentation files and 3 root metadata/manifest files.
The updater also appends this appendix to the existing complete inventory and
master handoff without replacing their historical content.

Changed runtime/source files
----------------------------
1. apps/api/app/core/config.py
   - MT5_SERVER_UTC_OFFSET_HOURS: parses and bounds the signed server offset.
   - Existing MT5 enablement, terms, terminal path, age and symbol settings are retained.
2. apps/api/app/providers/mt5_live.py
   - MetaTrader5QuoteProvider.__init__: validates and stores the configured offset.
   - MetaTrader5QuoteProvider._module: loads the optional Windows MT5 package.
   - MetaTrader5QuoteProvider.connect: initializes terminal and records non-account metadata.
   - MetaTrader5QuoteProvider._get: reads mapping/object fields.
   - MetaTrader5QuoteProvider._finite_float: rejects non-finite numeric values.
   - MetaTrader5QuoteProvider.snapshot: preserves raw timestamp, corrects UTC timestamp,
     computes age and validates the seven broker quotes.
   - MetaTrader5QuoteProvider.disconnect: closes the terminal bridge.
3. apps/api/app/services/live_market_data.py
   - _utc_now: returns a timezone-aware UTC timestamp.
   - LiveMarketDataService.__init__: initializes provider/session state and lock.
   - LiveMarketDataService._ensure_schema: creates schema and performs additive column migration.
   - LiveMarketDataService._guard_configuration: enforces explicit opt-in and data-terms gates.
   - LiveMarketDataService.connect: creates the provider with the configured server offset.
   - LiveMarketDataService.capture_snapshot: persists corrected and raw timestamp provenance.
   - LiveMarketDataService.disconnect: closes the provider and clears session state.
   - LiveMarketDataService.status: returns connection state and latest quote rows.
   - LiveMarketDataService.history: returns bounded append-only quote history.
   - LiveMarketDataService.reset_for_tests: resets test state.
4. apps/api/app/main.py
   - API metadata/root release version advanced to 1.0.1; routers remain unchanged.
5. apps/dashboard/src/LiveMarketPanel.tsx
   - formatPrice, formatTime, formatUtcTime and formatUtcOffset display quote data and configured offset; UTC quote labels now display actual UTC, while session times remain local.
   - LiveMarketPanel displays UTC correction and the corrected UTC quote time.
6. tests/test_live_market_data.py
   - Existing read-only and append-only coverage retained.
   - Added correction/provenance, fractional-offset and invalid-offset tests.

New configuration
-----------------
NEXORA_MT5_SERVER_UTC_OFFSET_HOURS defaults to 0 and accepts -14..+14,
including fractional hours. The updater adds value 2 to the local .env only
when the setting is absent, based on the observed MetaQuotes-Demo offset.

Compatibility
-------------
Existing quote records are not updated. The SQLite migration only adds the
source_event_ts_ms and server_utc_offset_seconds columns. The existing
append-only triggers remain in place. The raw MT5 timestamp is also retained
in payload_json for each new snapshot.

Tests added
-----------
- UTC+2 correction converts a simulated raw future timestamp into UTC.
- Raw source timestamp remains unchanged for audit.
- Corrected event age and VALID classification are checked.
- Fractional offsets are supported.
- NaN and offsets outside the supported range are rejected.
- Existing fake-provider connect/snapshot/history and append-only tests remain.

Runtime safety
--------------
No order or position methods are introduced. LIVE_TRADING_ENABLED remains
hard-disabled. No .data database file or snapshot is packaged in this ZIP.
