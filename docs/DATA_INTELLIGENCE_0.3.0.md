# Data Intelligence — Build 0.3.0 (current Forex scope note)

The original Data Hub implementation and its diagnostic/resampling contracts are retained. Build 0.5.0 narrows its active instrument inputs to EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD.

The current `/api/data/catalog` and `/api/data/imports` views include registered Forex pairs only. Legacy non-Forex rows remain in SQLite for audit/history but are not presented as active datasets. CSV OHLC import, quality diagnostics and conservative intraday resampling remain unchanged in purpose.

The weekday-gap estimate is still a simplified UTC approximation. A broker-specific Forex session calendar, DST-aware open/close schedule, provider gap-fill and tick/order-book ingestion are not implemented by Build 0.5.0. Do not interpret the Data Hub as a live collector.
