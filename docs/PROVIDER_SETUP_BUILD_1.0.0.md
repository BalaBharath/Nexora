# Build 1.0.0 — optional MT5 quote bridge setup

## Supported approach

Nexora connects to a locally installed MetaTrader 5 terminal using the official
MetaTrader5 Python package. The official interface initializes the terminal,
selects symbols in Market Watch, and reads a symbol's last tick. MT5 timestamps
are interpreted as UTC. The package is optional and Windows-only in this build. The pinned 5.0.6231
release publishes a CPython 3.13 Windows x86-64 wheel; confirm your local
Python architecture before installing.

Official references:

- Python integration overview: https://www.mql5.com/en/docs/python_metatrader5
- `initialize`: https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py
- `symbol_info_tick`: https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfotick_py
- `copy_ticks_from` (documented for a future full tick recorder): https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksfrom_py
- MetaTrader5 package on PyPI: https://pypi.org/project/metatrader5/

## Setup

1. Review the broker/platform's terms for local market-data access, storage,
   research and redistribution. Nexora cannot determine your broker contract.
2. Install MT5 from your chosen broker/platform source, open the terminal and
   sign in manually. Use a demo account for first validation.
3. Install the optional Python bridge from the Nexora project root:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements-mt5.txt
   ```

4. Add to the existing local `.env`:

   ```dotenv
   NEXORA_MT5_LIVE_DATA_ENABLED=true
   NEXORA_MT5_DATA_TERMS_CONFIRMED=true
   ```

5. Optional: configure the terminal path and exact broker symbol names. Some
   brokers use suffixes such as `.a`, `.pro` or prefixes in Market Watch.
6. Restart the backend, open Data Hub, click Connect MT5, then Capture quote
   snapshot. Confirm current timestamps and `VALID` status before relying on
   the feed for further development.

Do not put account numbers, passwords or API keys into the Nexora `.env`,
source files, issues, screenshots or chat. The adapter does not request or
store MT5 account information.

## Honest limits

This build captures one current quote snapshot only when the user clicks the
button. It is not a websocket, continuous poller or complete tick recorder.
It does not fill the PIT bars archive, build live candles or change strategy
inputs. Quotes remain attributable to one broker/terminal. No order or position
methods are exposed, and real trading remains disabled.
