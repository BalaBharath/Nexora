"""Read-only MetaTrader 5 quote snapshot adapter.

This module deliberately uses only terminal initialization, symbol metadata,
Market Watch selection and the last-tick API. It has no order/position code.
The optional MetaTrader5 wheel is imported lazily so CI and non-Windows
research environments do not require it.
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
        mt5_module: Any | None = None,
    ) -> None:
        self.terminal_path = terminal_path.strip() if terminal_path else ""
        self.symbol_map = dict(symbol_map or {})
        self.max_quote_age_seconds = max(1, int(max_quote_age_seconds))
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

        # Keep only non-account metadata. Account number, balance and credentials
        # are never requested or retained by this adapter.
        self._terminal = {
            "name": str(getattr(terminal_info, "name", "MetaTrader 5")),
            "company": str(getattr(terminal_info, "company", "") or "Unknown broker"),
            "version": list(mt5.version()) if mt5.version() else None,
        }
        self._connected = True
        return dict(self._terminal)

    @staticmethod
    def _get(value: Any, key: str, default: Any = None) -> Any:
        if value is None:
            return default
        if isinstance(value, dict):
            return value.get(key, default)
        return getattr(value, key, default)

    @staticmethod
    def _finite_float(value: Any) -> float | None:
        try:
            result = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return result if math.isfinite(result) else None

    def snapshot(self) -> list[dict[str, Any]]:
        if not self._connected:
            raise RuntimeError("MT5 is not connected. Connect the terminal first.")
        mt5 = self._module()
        observed_at = datetime.now(timezone.utc)
        quotes: list[dict[str, Any]] = []

        for instrument in get_instruments():
            symbol = instrument["symbol"]
            source_symbol = str(self.symbol_map.get(symbol, symbol)).strip()
            quote: dict[str, Any] = {
                "symbol": symbol,
                "source_symbol": source_symbol,
                "event_ts_ms": None,
                "event_time": None,
                "bid": None,
                "ask": None,
                "last": None,
                "volume": None,
                "volume_real": None,
                "flags": None,
                "digits": None,
                "point": None,
                "spread": None,
                "spread_points": None,
                "age_seconds": None,
                "quality_status": "UNAVAILABLE",
                "error": None,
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
                event_ts_ms = int(self._get(tick, "time_msc", 0) or 0)
                if event_ts_ms <= 0:
                    event_ts_ms = int(self._get(tick, "time", 0) or 0) * 1000
                if event_ts_ms > 0:
                    event_time = datetime.fromtimestamp(event_ts_ms / 1000, tz=timezone.utc).isoformat()
                    age_seconds = (observed_at.timestamp() * 1000 - event_ts_ms) / 1000
                else:
                    event_time = None
                    age_seconds = None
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
                    "event_ts_ms": event_ts_ms or None,
                    "event_time": event_time,
                    "bid": bid,
                    "ask": ask,
                    "last": self._finite_float(self._get(tick, "last", 0.0)),
                    "volume": self._finite_float(self._get(tick, "volume", 0.0)),
                    "volume_real": self._finite_float(self._get(tick, "volume_real", 0.0)),
                    "flags": int(self._get(tick, "flags", 0) or 0),
                    "digits": int(self._get(info, "digits", 0) or 0),
                    "point": point,
                    "spread": spread,
                    "spread_points": spread_points,
                    "age_seconds": round(age_seconds, 3) if age_seconds is not None else None,
                    "quality_status": quality,
                })
            except Exception as exc:  # One missing pair must not hide the other six.
                quote["error"] = str(exc)[:500]
            quotes.append(quote)
        return quotes

    def disconnect(self) -> None:
        if self._connected and self._mt5 is not None:
            try:
                self._mt5.shutdown()
            finally:
                self._connected = False
                self._terminal = {}
