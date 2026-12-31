# Nexora Builds 1.1.0–1.3.0 — MT5 live research setup

## Prerequisites

- Windows desktop with MetaTrader 5 installed and signed in manually.
- The intended seven Forex symbols are available in Market Watch.
- The optional `MetaTrader5` Python package is installed in Nexora's `.venv`.
- `NEXORA_MT5_LIVE_DATA_ENABLED=true` and `NEXORA_MT5_DATA_TERMS_CONFIRMED=true` are set in the local `.env` only after reviewing the broker/platform data-use terms.
- `NEXORA_MT5_SERVER_UTC_OFFSET_HOURS` remains set to the verified value for this exact server. The offset is not global or universal. Re-check it after changing server/broker or a seasonal server-clock change.

MetaQuotes' Python reference describes `copy_ticks_from` as returning a NumPy array of tick records with named price/time/flag fields, and says query datetimes should be timezone-aware UTC. Nexora uses a UTC-aware cursor and preserves the original MT5 timestamp representation separately from its explicitly offset-normalized research time. References:

- https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksfrom_py
- https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py

The offset correction exists because this user's MetaQuotes-Demo terminal produced a repeatable roughly two-hour discrepancy against the Windows UTC clock in the observed session. This observed behaviour must not be generalized to other MT5 servers. If the source timestamps already represent UTC, set the offset to `0`.

## Apply

1. Stop Nexora backend and dashboard (`Ctrl+C` in their PowerShell windows).
2. Extract the combined overlay ZIP into `D:\Project - S` and choose Replace when prompted.
3. Run:

   ```powershell
   cd "D:\Project - S"
   .\.venv\Scripts\python.exe scripts\apply-build-1.3.0.py
   ```

4. Restart backend and dashboard:

   ```powershell
   .\scripts\run-backend.ps1
   ```

   In another PowerShell window:

   ```powershell
   cd "D:\Project - S"
   .\scripts\run-dashboard.ps1
   ```

5. Open Data Hub. Connect MT5 as before. The recorder does not auto-start.
6. Click **Start recording** and leave Nexora/MT5 running while collecting. Status refreshes every five seconds. Per-symbol feed state is `FRESH`, `STALE` or `NO_DATA`; `STALE` may simply mean no quote updates during a closed/quiet market period, not a confirmed data gap.
7. Wait for a full minute bucket to close. The recorder builds completed 1m quote bars periodically. Use the timeframe selector and **Build completed bars** to create 5m/15m/1h bars from saved ticks.
8. Stop recording when finished. The saved tick and bar records remain local.

## Paper-only validation

The paper panel requires a recent valid recorded tick. Enter:

- pair and LONG/SHORT side;
- quantity in base units (for example, `10000` means 10,000 units of the base currency, not 0.1 lots);
- slippage basis points per side;
- commission basis points per side.

Enter zero only when intentionally testing a zero-cost assumption. The fill is simulated at the correct side of the latest quote, then adverse slippage and commission are applied. Closing asks for exit slippage and exit commission separately. Results are in quote currency, not account currency.

Do not interpret the simulator as a broker execution model. It does not model margin, leverage, financing, partial fills, queue priority, liquidity impact or account conversion. It never sends orders.

## Validation commands

```powershell
cd "D:\Project - S"
.\.venv\Scripts\python.exe -m pytest
cd apps\dashboard
npm run build
cd ..\..
```

Then inspect Data Hub: recorder per-pair counts and errors, completed bars/revisions, and paper fills. Do not commit until both validation commands succeed and the MT5 recorder has been manually observed.

## Storage / operating caution

Ticks and fill events are local runtime data under `.data` and are append-only. The ZIP and updater do not include, delete, or rewrite `.data` or `.env`. Tick history can grow quickly; start recording intentionally, monitor database size, and stop when collection is not needed. No automatic retention or pruning is enabled.
