"""Read-only MT5 quote and tick-history adapter.

No account, order, position, or execution API is used. Raw MT5 timestamps are
preserved; event_ts_ms is normalized with the explicitly configured offset.
"""
from __future__ import annotations

import importlib
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..domain.instruments import get_instruments


class MetaTrader5QuoteProvider:
    provider_id = "mt5_broker_terminal"

    def __init__(
        self,
        terminal_path: str | None = None,
        symbol_map: dict[str, str] | None = None,
        max_quote_age_seconds: int = 60,
        server_utc_offset_hours: float = 0.0,
        mt5_module: Any | None = None,
    ) -> None:
        self.terminal_path = terminal_path.strip() if terminal_path else ""
        self.symbol_map = dict(symbol_map or {})
        self.max_quote_age_seconds = max(1, int(max_quote_age_seconds))
        try:
            offset = float(server_utc_offset_hours)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("MT5 server UTC offset must be between -14 and +14 hours") from exc
        if not math.isfinite(offset) or not -14.0 <= offset <= 14.0:
            raise ValueError("MT5 server UTC offset must be between -14 and +14 hours")
        self.server_utc_offset_hours = offset
        self.server_utc_offset_seconds = int(round(offset * 3600))
        self._mt5 = mt5_module
        self._connected = False
        self._terminal: dict[str, Any] = {}

    def _module(self):
        if sys.platform != "win32":
            raise RuntimeError(
                "The official MetaTrader5 Python package is Windows-only. "
                "Run Nexora on the Windows machine where the MT5 terminal is installed."
            )
        if self._mt5 is None:
            try:
                self._mt5 = importlib.import_module("MetaTrader5")
            except ImportError as exc:
                raise RuntimeError(
                    "MetaTrader5 Python package is not installed. Run: "
                    ".\\.venv\\Scripts\\python.exe -m pip install -r requirements-mt5.txt"
                ) from exc
        return self._mt5

    def connect(self) -> dict[str, Any]:
        mt5 = self._module()
        if self._connected:
            return dict(self._terminal)
        if self.terminal_path:
            path = Path(self.terminal_path).expanduser()
            if not path.is_file():
                raise RuntimeError(f"MT5 terminal executable was not found: {path}")
            initialized = mt5.initialize(path=str(path))
        else:
            initialized = mt5.initialize()
        if not initialized:
            detail = mt5.last_error() if hasattr(mt5, "last_error") else "unknown MT5 error"
            raise RuntimeError(f"MetaTrader 5 terminal initialization failed: {detail}")

        terminal_info = mt5.terminal_info()
        if terminal_info is None:
            detail = mt5.last_error() if hasattr(mt5, "last_error") else "terminal info unavailable"
            mt5.shutdown()
            raise RuntimeError(f"MetaTrader 5 terminal information is unavailable: {detail}")
        if getattr(terminal_info, "connected", True) is False:
            mt5.shutdown()
            raise RuntimeError("MT5 terminal is open but is not connected to its broker/server.")

        version = mt5.version()
        self._terminal = {
            "name": str(getattr(terminal_info, "name", "MetaTrader 5")),
            "company": str(getattr(terminal_info, "company", "") or "Unknown broker"),
            "version": list(version) if version else None,
        }
        self._connected = True
        return dict(self._terminal)

    @staticmethod
    def _get(value: Any, key: str, default: Any = None) -> Any:
        if value is None:
            return default
        if isinstance(value, dict):
            return value.get(key, default)
        # numpy.void structured-array records support key indexing, not getattr.
        try:
            return value[key]
        except (TypeError, KeyError, IndexError, ValueError):
            return getattr(value, key, default)

    @staticmethod
    def _finite_float(value: Any) -> float | None:
        try:
            result = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return result if math.isfinite(result) else None

    def _timestamp_fields(self, source_event_ts_ms: int) -> tuple[int, str, str]:
        event_ts_ms = source_event_ts_ms - self.server_utc_offset_seconds * 1000
        source_event_time = datetime.fromtimestamp(
            source_event_ts_ms / 1000, tz=timezone.utc
        ).isoformat()
        event_time = datetime.fromtimestamp(event_ts_ms / 1000, tz=timezone.utc).isoformat()
        return event_ts_ms, source_event_time, event_time

    def snapshot(self) -> list[dict[str, Any]]:
        if not self._connected:
            raise RuntimeError("MT5 is not connected. Connect the terminal first.")
        mt5 = self._module()
        observed_epoch_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        quotes: list[dict[str, Any]] = []

        for instrument in get_instruments():
            symbol = instrument["symbol"]
            source_symbol = str(self.symbol_map.get(symbol, symbol)).strip()
            quote: dict[str, Any] = {
                "symbol": symbol, "source_symbol": source_symbol,
                "event_ts_ms": None, "source_event_ts_ms": None,
                "server_utc_offset_seconds": self.server_utc_offset_seconds,
                "source_event_time": None, "event_time": None,
                "bid": None, "ask": None, "last": None,
                "volume": None, "volume_real": None, "flags": None,
                "digits": None, "point": None, "spread": None,
                "spread_points": None, "age_seconds": None,
                "quality_status": "UNAVAILABLE", "error": None,
            }
            try:
                if not mt5.symbol_select(source_symbol, True):
                    detail = mt5.last_error() if hasattr(mt5, "last_error") else "symbol_select failed"
                    raise RuntimeError(f"Could not select {source_symbol} in Market Watch: {detail}")
                info = mt5.symbol_info(source_symbol)
                tick = mt5.symbol_info_tick(source_symbol)
                if info is None or tick is None:
                    detail = mt5.last_error() if hasattr(mt5, "last_error") else "quote unavailable"
                    raise RuntimeError(f"No symbol metadata or latest quote for {source_symbol}: {detail}")

                bid = self._finite_float(self._get(tick, "bid", 0.0))
                ask = self._finite_float(self._get(tick, "ask", 0.0))
                source_ms = int(self._get(tick, "time_msc", 0) or 0)
                if source_ms <= 0:
                    source_ms = int(self._get(tick, "time", 0) or 0) * 1000
                if source_ms > 0:
                    event_ms, source_iso, event_iso = self._timestamp_fields(source_ms)
                    age_seconds = (observed_epoch_ms - event_ms) / 1000
                else:
                    event_ms, source_iso, event_iso, age_seconds = 0, None, None, None
                point = self._finite_float(self._get(info, "point", 0.0))
                spread = ask - bid if bid is not None and ask is not None and bid > 0 and ask > 0 else None
                spread_points = spread / point if spread is not None and point is not None and point > 0 else None
                quality = "VALID"
                if bid is None or ask is None or bid <= 0 or ask <= 0:
                    quality = "INVALID_PRICE"
                elif ask < bid:
                    quality = "CROSSED_QUOTE"
                elif age_seconds is None:
                    quality = "MISSING_TIMESTAMP"
                elif age_seconds < -5:
                    quality = "FUTURE_TIMESTAMP"
                elif age_seconds > self.max_quote_age_seconds:
                    quality = "STALE"
                quote.update({
                    "event_ts_ms": event_ms or None,
                    "source_event_ts_ms": source_ms or None,
                    "source_event_time": source_iso,
                    "event_time": event_iso,
                    "bid": bid, "ask": ask,
                    "last": self._finite_float(self._get(tick, "last", 0.0)),
                    "volume": self._finite_float(self._get(tick, "volume", 0.0)),
                    "volume_real": self._finite_float(self._get(tick, "volume_real", 0.0)),
                    "flags": int(self._get(tick, "flags", 0) or 0),
                    "digits": int(self._get(info, "digits", 0) or 0),
                    "point": point, "spread": spread, "spread_points": spread_points,
                    "age_seconds": round(age_seconds, 3) if age_seconds is not None else None,
                    "quality_status": quality,
                })
            except Exception as exc:
                quote["error"] = str(exc)[:500]
            quotes.append(quote)
        return quotes

    def read_ticks_from(self, source_symbol: str, from_event_ts_ms: int, count: int = 1000) -> list[dict[str, Any]]:
        """Read a bounded batch of quote-change ticks from an aware UTC cursor."""
        if not self._connected:
            raise RuntimeError("MT5 is not connected. Connect the terminal first.")
        mt5 = self._module()
        if not mt5.symbol_select(source_symbol, True):
            raise RuntimeError(f"Could not select {source_symbol}: {mt5.last_error()}")
        # The recorder watermark is stored in Nexora-normalized UTC. Convert it
        # back into the configured source timestamp domain before querying MT5;
        # otherwise a non-zero server offset can repeatedly fetch old history.
        source_from_ms = max(
            0, int(from_event_ts_ms) + self.server_utc_offset_seconds * 1000
        )
        start = datetime.fromtimestamp(source_from_ms / 1000, tz=timezone.utc)
        flags = getattr(mt5, "COPY_TICKS_INFO", getattr(mt5, "COPY_TICKS_ALL", 0))
        rows = mt5.copy_ticks_from(source_symbol, start, max(1, min(int(count), 5000)), flags)
        if rows is None:
            detail = mt5.last_error() if hasattr(mt5, "last_error") else "copy_ticks_from returned None"
            raise RuntimeError(f"MT5 tick history request failed for {source_symbol}: {detail}")

        result: list[dict[str, Any]] = []
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        for row in rows:
            source_ms = int(self._get(row, "time_msc", 0) or 0)
            if source_ms <= 0:
                source_ms = int(self._get(row, "time", 0) or 0) * 1000
            if source_ms <= 0:
                continue
            event_ms, source_iso, event_iso = self._timestamp_fields(source_ms)
            bid = self._finite_float(self._get(row, "bid", 0.0))
            ask = self._finite_float(self._get(row, "ask", 0.0))
            last = self._finite_float(self._get(row, "last", 0.0))
            volume = self._finite_float(self._get(row, "volume", 0.0))
            volume_real = self._finite_float(self._get(row, "volume_real", 0.0))
            quality = "VALID"
            if bid is None or ask is None or bid <= 0 or ask <= 0:
                quality = "INVALID_PRICE"
            elif ask < bid:
                quality = "CROSSED_QUOTE"
            age = (now_ms - event_ms) / 1000
            if quality == "VALID" and age < -5:
                quality = "FUTURE_TIMESTAMP"
            result.append({
                "source_event_ts_ms": source_ms, "source_event_time": source_iso,
                "event_ts_ms": event_ms, "event_time": event_iso,
                "server_utc_offset_seconds": self.server_utc_offset_seconds,
                "bid": bid, "ask": ask, "last": last, "volume": volume,
                "volume_real": volume_real,
                "flags": int(self._get(row, "flags", 0) or 0),
                "age_seconds": round(age, 3), "quality_status": quality,
            })
        result.sort(key=lambda item: (item["event_ts_ms"], item["source_event_ts_ms"], item["flags"]))
        return result

    def disconnect(self) -> None:
        if self._connected and self._mt5 is not None:
            try:
                self._mt5.shutdown()
            finally:
                self._connected = False
                self._terminal = {}
