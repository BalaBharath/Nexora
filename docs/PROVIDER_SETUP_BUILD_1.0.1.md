# MT5 timestamp setup — Build 1.0.1

The MT5 terminal is already connected in the user's environment. This release addresses the observed approximately two-hour positive timestamp offset on the MetaQuotes-Demo feed.

## Local configuration

The updater adds this key to the existing `.env` only when it is absent:

```env
NEXORA_MT5_SERVER_UTC_OFFSET_HOURS=2
```

Do not add account IDs, passwords or investor credentials to Nexora. Do not change `NEXORA_MT5_LIVE_DATA_ENABLED` or `NEXORA_MT5_DATA_TERMS_CONFIRMED` as part of this timestamp fix.

## Offset convention

The setting is the broker-server offset from UTC. A broker server clock at UTC+2 is configured as `2`; UTC-5 is `-5`; UTC is `0`; India Standard Time, if ever used as a broker server offset, is `5.5`.

Nexora calculates:

`corrected_utc_ms = raw_mt5_timestamp_ms - (server_utc_offset_hours * 3_600_000)`

The original source timestamp is retained separately. The corrected UTC timestamp is used for display and freshness checks.

## Important maintenance

This setting is provider/server-specific and can change with broker daylight-saving rules. The observed UTC+2 value is based on the user's five consecutive MetaQuotes-Demo tick checks on 2026-12-31; it is not a universal MT5 rule. Re-check the offset after changing broker/server or when a seasonal server-clock change occurs. Set the value to `0` when the MT5 timestamp already represents UTC.

## Verification

After applying the overlay and restarting the backend, reconnect MT5 and capture a fresh snapshot. Expect seven pairs, plausible small non-negative ages, and `VALID` quality when the prices are fresh. Older Build 1.0.0 snapshots are preserved unchanged and may still show `FUTURE_TIMESTAMP`; compare the newly captured snapshot time.
