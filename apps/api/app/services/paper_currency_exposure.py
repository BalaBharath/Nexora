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
    """Compute current exposure using only fresh quotes from the active MT5 source."""
    from .live_paper import _ensure_schema
    _ensure_schema()
    source = _current_source()
    if source is None:
        return {"status": "UNAVAILABLE", "complete": False,
                "reason": "Connect the MT5 adapter before calculating currency exposure.",
                "live_trading_enabled": False}
    with db_session() as conn:
        positions = [dict(row) for row in conn.execute(
            """SELECT position_id,symbol,side,quantity_units,entry_price,provider_id,broker_label
               FROM live_paper_positions WHERE status='OPEN' ORDER BY opened_at,position_id"""
        ).fetchall()]
        if not positions:
            return {"status": "READY", "complete": True, "provider_id": source[0],
                    "broker_label": source[1], "open_position_count": 0,
                    "currency_exposures": [], "gross_exposure_usd": 0.0,
                    "positions": [], "live_trading_enabled": False,
                    "method": "CURRENT_BROKER_MID_MARKS; NO_OPEN_POSITIONS"}
        quote_cache: dict[str, dict[str, Any]] = {}
        errors: list[str] = []
        for symbol in sorted({str(p["symbol"]).upper() for p in positions}):
            try:
                quote_cache[symbol] = _quote(conn, symbol, *source)
            except Exception as exc:
                errors.append(f"{symbol}: {str(exc)[:300]}")
        if errors:
            return {"status": "INCOMPLETE", "complete": False,
                    "provider_id": source[0], "broker_label": source[1],
                    "open_position_count": len(positions), "errors": errors,
                    "reason": "At least one open-position mark quote is missing or stale; totals are withheld.",
                    "live_trading_enabled": False}
        mid_by_symbol = {symbol: (quote["bid"] + quote["ask"]) / 2.0
                         for symbol, quote in quote_cache.items()}
        try:
            balances = calculate_currency_exposure_units(positions=positions,
                                                          mid_by_symbol=mid_by_symbol)
        except ValueError as exc:
            return {"status": "INCOMPLETE", "complete": False,
                    "provider_id": source[0], "broker_label": source[1],
                    "open_position_count": len(positions), "errors": [str(exc)],
                    "live_trading_enabled": False}
        exposures = []
        conversion_errors = []
        for currency, signed_units in balances.items():
            try:
                rate, source_info = _usd_conversion(currency, quote_cache, conn, source)
                usd_value = signed_units * rate
                exposures.append({"currency": currency, "signed_units": round(signed_units, 8),
                                  "usd_conversion_rate": round(rate, 12),
                                  "signed_exposure_usd": round(usd_value, 8),
                                  "absolute_exposure_usd": round(abs(usd_value), 8),
                                  "conversion_source": source_info})
            except Exception as exc:
                conversion_errors.append(f"{currency}: {str(exc)[:300]}")
        if conversion_errors:
            return {"status": "INCOMPLETE", "complete": False,
                    "provider_id": source[0], "broker_label": source[1],
                    "open_position_count": len(positions), "currency_exposures": exposures,
                    "errors": conversion_errors,
                    "reason": "At least one currency could not be converted to USD; gross totals are withheld.",
                    "live_trading_enabled": False}
        gross = sum(item["absolute_exposure_usd"] for item in exposures)
        position_marks = []
        for position in positions:
            quote = quote_cache[str(position["symbol"]).upper()]
            position_marks.append({"position_id": position["position_id"],
                                   "symbol": position["symbol"], "side": position["side"],
                                   "quantity_units": float(position["quantity_units"]),
                                   "mark_mid": round((quote["bid"]+quote["ask"])/2.0, 10),
                                   "quote_age_seconds": quote["age_seconds"],
                                   "quote_tick_id": quote["tick_id"]})
    return {"status": "READY", "complete": True, "provider_id": source[0],
            "broker_label": source[1], "open_position_count": len(positions),
            "currency_exposures": exposures, "gross_exposure_usd": round(gross, 8),
            "positions": position_marks,
            "method": "Signed base/quote currency legs marked at active-broker midpoint; USD-converted at fresh active-broker cross mids.",
            "limitations": [
                "Exposure is a current notional currency-balance view, not VaR, margin, liquidation value or a risk forecast.",
                "It excludes financing, swaps, spread liquidation costs and future price movement.",
                "All required position and conversion quotes must be fresh and from the same active broker source.",
                "Historical-paper and real broker accounts are outside this snapshot.",
            ], "live_trading_enabled": False}
