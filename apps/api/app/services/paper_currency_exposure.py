"""Active-broker mark-to-market currency exposure for open live-paper positions."""
from __future__ import annotations

import math
from typing import Any

from ..core.database import db_session
from ..domain.instruments import get_instrument
from .live_paper import _current_source, _quote

BASE_TO_USD_PAIR = {"EUR": "EURUSD", "GBP": "GBPUSD", "AUD": "AUDUSD", "NZD": "NZDUSD"}
USD_TO_QUOTE_PAIR = {"JPY": "USDJPY", "CAD": "USDCAD", "CHF": "USDCHF"}


def calculate_currency_exposure_units(*, positions: list[dict[str, Any]],
                                       mid_by_symbol: dict[str, float]) -> dict[str, float]:
    """Return signed currency-unit balances before converting each currency to USD."""
    balances: dict[str, float] = {}
    for position in positions:
        instrument = get_instrument(str(position["symbol"]))
        if instrument is None:
            raise ValueError(f"Unsupported position instrument: {position['symbol']}")
        symbol = str(position["symbol"]).upper()
        if symbol not in mid_by_symbol:
            raise ValueError(f"Missing mark quote for {symbol}")
        mid = float(mid_by_symbol[symbol])
        quantity = float(position["quantity_units"])
        if not math.isfinite(mid) or mid <= 0 or not math.isfinite(quantity) or quantity <= 0:
            raise ValueError(f"Invalid mark or quantity for {symbol}")
        side = str(position["side"]).upper()
        if side not in {"LONG", "SHORT"}:
            raise ValueError(f"Invalid position side for {symbol}")
        signed = quantity if side == "LONG" else -quantity
        base, quote = instrument["base"], instrument["quote"]
        balances[base] = balances.get(base, 0.0) + signed
        balances[quote] = balances.get(quote, 0.0) - signed * mid
    return {currency: amount for currency, amount in sorted(balances.items())
            if abs(amount) > 1e-10}


def _usd_conversion(currency: str, quote_cache: dict[str, dict[str, Any]],
                    conn, source: tuple[str, str]) -> tuple[float, dict[str, Any]]:
    if currency == "USD":
        return 1.0, {"symbol": "USD", "rate": 1.0, "method": "IDENTITY"}
    if currency in BASE_TO_USD_PAIR:
        symbol = BASE_TO_USD_PAIR[currency]
        direction = "DIRECT"
    elif currency in USD_TO_QUOTE_PAIR:
        symbol = USD_TO_QUOTE_PAIR[currency]
        direction = "INVERSE"
    else:
        raise ValueError(f"USD conversion is not configured for {currency}")
    quote = quote_cache.get(symbol)
    if quote is None:
        quote = _quote(conn, symbol, *source)
        quote_cache[symbol] = quote
    mid = (float(quote["bid"]) + float(quote["ask"])) / 2.0
    if not math.isfinite(mid) or mid <= 0:
        raise ValueError(f"Invalid {symbol} conversion mid-price")
    rate = mid if direction == "DIRECT" else 1.0 / mid
    return rate, {"symbol": symbol, "rate": rate, "method": direction,
                  "tick_id": quote["tick_id"], "event_time": quote["event_time"],
                  "age_seconds": quote["age_seconds"]}


def currency_exposure_snapshot() -> dict[str, Any]:
    """Return combined legacy and unified Live-Paper currency exposure."""
    from .unified_paper_risk import unified_currency_exposure_snapshot

    return unified_currency_exposure_snapshot()
