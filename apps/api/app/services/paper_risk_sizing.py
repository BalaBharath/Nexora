"""Live-quote, USD-account position sizing for Nexora's simulated Forex ledger.

This module calculates a proposed base-unit quantity from a user-entered stop
price and the currently connected MT5 broker quote. It never submits an order.
"""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_FLOOR
from datetime import datetime, timezone
from typing import Any

from ..core import config
from ..core.database import db_session
from ..domain.instruments import get_instrument
from .portfolio_risk import evaluate_paper_entry

MAX_RISK_PER_TRADE_PERCENT = 2.0
MAX_ACCOUNT_EQUITY_USD = 100_000_000.0
MAX_POSITION_UNITS = 1_000_000_000
SUPPORTED_QUOTE_CURRENCIES = {"USD", "JPY", "CAD", "CHF"}


def calculate_size_from_prices(
    *,
    symbol: str,
    side: str,
    entry_price: float,
    stop_loss_price: float,
    account_equity_usd: float,
    risk_percent: float,
    quote_to_usd_rate: float,
) -> dict[str, Any]:
    """Pure sizing calculation. Quantity is whole base-currency units, not lots."""
    normalized_symbol = str(symbol).upper().replace("/", "").strip()
    normalized_side = str(side).upper().strip()
    instrument = get_instrument(normalized_symbol)
    if instrument is None:
        raise ValueError(f"Unsupported Forex pair: {normalized_symbol}")
    if normalized_side not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")

    values = {
        "entry_price": entry_price,
        "stop_loss_price": stop_loss_price,
        "account_equity_usd": account_equity_usd,
        "risk_percent": risk_percent,
        "quote_to_usd_rate": quote_to_usd_rate,
    }
    parsed: dict[str, float] = {}
    for name, raw in values.items():
        try:
            number = float(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"{name} must be a finite number") from exc
        if not math.isfinite(number):
            raise ValueError(f"{name} must be a finite number")
        parsed[name] = number

    entry = parsed["entry_price"]
    stop = parsed["stop_loss_price"]
    equity = parsed["account_equity_usd"]
    risk_pct = parsed["risk_percent"]
    conversion = parsed["quote_to_usd_rate"]
    if entry <= 0 or stop <= 0:
        raise ValueError("entry_price and stop_loss_price must be greater than zero")
    if equity <= 0 or equity > MAX_ACCOUNT_EQUITY_USD:
        raise ValueError(f"account_equity_usd must be greater than zero and no more than {MAX_ACCOUNT_EQUITY_USD:g}")
    if not 0.01 <= risk_pct <= MAX_RISK_PER_TRADE_PERCENT:
        raise ValueError(f"risk_percent must be between 0.01 and {MAX_RISK_PER_TRADE_PERCENT:g}")
    if conversion <= 0:
        raise ValueError("quote_to_usd_rate must be greater than zero")

    if normalized_side == "LONG" and stop >= entry:
        raise ValueError("For LONG sizing, stop_loss_price must be below the live ask entry price")
    if normalized_side == "SHORT" and stop <= entry:
        raise ValueError("For SHORT sizing, stop_loss_price must be above the live bid entry price")

    quote_currency = str(instrument["quote"]).upper()
    if quote_currency not in SUPPORTED_QUOTE_CURRENCIES:
        raise ValueError(f"USD account conversion is not implemented for quote currency {quote_currency}")

    # Decimal arithmetic avoids flooring 19,999.999999999996 to 19,999 when
    # the mathematically exact size is 20,000 base units.
    distance_decimal = abs(Decimal(str(entry)) - Decimal(str(stop)))
    conversion_decimal = Decimal(str(conversion))
    risk_budget_decimal = Decimal(str(equity)) * Decimal(str(risk_pct)) / Decimal("100")
    risk_per_base_unit_decimal = distance_decimal * conversion_decimal
    quantity_units = int((risk_budget_decimal / risk_per_base_unit_decimal).to_integral_value(rounding=ROUND_FLOOR))
    if quantity_units < 1:
        raise ValueError("The risk budget is too small for even one base-currency unit at this stop distance")
    if quantity_units > MAX_POSITION_UNITS:
        raise ValueError(f"Calculated size exceeds the hard limit of {MAX_POSITION_UNITS:,} base units")

    distance = float(distance_decimal)
    pip_size = 0.01 if quote_currency == "JPY" else 0.0001
    stop_distance_pips = distance / pip_size
    risk_budget_usd = float(risk_budget_decimal)
    risk_per_base_unit_usd = float(risk_per_base_unit_decimal)
    estimated_stop_loss_usd = float(Decimal(quantity_units) * risk_per_base_unit_decimal)
    return {
        "symbol": normalized_symbol,
        "side": normalized_side,
        "account_currency": "USD",
        "account_equity_usd": equity,
        "risk_percent": risk_pct,
        "risk_budget_usd": round(risk_budget_usd, 8),
        "entry_reference_price": entry,
        "stop_loss_price_for_sizing_only": stop,
        "quote_currency": quote_currency,
        "pip_size": pip_size,
        "stop_distance_pips": round(stop_distance_pips, 4),
        "quote_to_usd_rate": round(conversion, 10),
        "quantity_units": int(quantity_units),
        "estimated_stop_loss_usd": round(estimated_stop_loss_usd, 8),
        "estimated_risk_percent": round(estimated_stop_loss_usd / equity * 100.0, 6),
        "unit_convention": "whole base-currency units; not broker lots",
    }


def _active_source() -> tuple[str, str]:
    from .live_market_data import live_market_service

    with live_market_service._lock:
        provider = live_market_service._provider
        if provider is None or not live_market_service._connected_at:
            raise ValueError("The MT5 live market-data adapter is disconnected. Connect MT5 before calculating live-quote size.")
        return str(provider.provider_id), str(live_market_service._broker_label or "Unknown broker")


def _fresh_quote(conn, symbol: str, provider_id: str, broker_label: str) -> dict[str, Any]:
    if symbol not in config.MT5_SYMBOL_MAP:
        raise ValueError(f"Unsupported active Forex pair: {symbol}")
    row = conn.execute(
        """SELECT tick_id,event_time,event_ts_ms,bid,ask,quality_status,provider_id,broker_label
           FROM live_ticks WHERE symbol=? AND provider_id=? AND broker_label=?
           ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 1""",
        (symbol, provider_id, broker_label),
    ).fetchone()
    if row is None:
        raise ValueError(f"No recorded live tick is available for {symbol} from the active broker source")
    if row["quality_status"] != "VALID" or row["bid"] is None or row["ask"] is None:
        raise ValueError(f"The latest {symbol} broker tick is not a valid two-sided quote")
    bid, ask = float(row["bid"]), float(row["ask"])
    if not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask < bid:
        raise ValueError(f"The latest {symbol} broker quote failed price validation")
    if row["event_ts_ms"] is None:
        raise ValueError(f"The latest {symbol} quote has no normalized UTC event timestamp")
    age_seconds = (datetime.now(timezone.utc).timestamp() * 1000.0 - int(row["event_ts_ms"])) / 1000.0
    if age_seconds < -5:
        raise ValueError(f"The latest {symbol} quote is future-dated after UTC normalization")
    if age_seconds > max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS)):
        raise ValueError(f"The latest {symbol} quote is stale ({age_seconds:.1f}s old)")
    return {
        "tick_id": str(row["tick_id"]),
        "event_time": row["event_time"],
        "age_seconds": round(age_seconds, 3),
        "bid": bid,
        "ask": ask,
        "mid": (bid + ask) / 2.0,
        "provider_id": str(row["provider_id"]),
        "broker_label": str(row["broker_label"]),
    }


def calculate_live_paper_size(
    *,
    symbol: str,
    side: str,
    account_equity_usd: float,
    risk_percent: float,
    stop_loss_price: float,
) -> dict[str, Any]:
    """Size using fresh active-broker quotes; return a preflight, never an order."""
    normalized_symbol = str(symbol).upper().replace("/", "").strip()
    normalized_side = str(side).upper().strip()
    instrument = get_instrument(normalized_symbol)
    if instrument is None:
        raise ValueError(f"Unsupported Forex pair: {normalized_symbol}")
    quote_currency = str(instrument["quote"]).upper()
    if quote_currency not in SUPPORTED_QUOTE_CURRENCIES:
        raise ValueError(f"USD account conversion is not implemented for quote currency {quote_currency}")

    provider_id, broker_label = _active_source()
    conversion_symbol = None if quote_currency == "USD" else f"USD{quote_currency}"
    if conversion_symbol and conversion_symbol not in config.MT5_SYMBOL_MAP:
        raise ValueError(f"No configured USD conversion pair is available for {quote_currency}")

    with db_session() as conn:
        quote = _fresh_quote(conn, normalized_symbol, provider_id, broker_label)
        entry_reference = quote["ask"] if normalized_side == "LONG" else quote["bid"]
        if quote_currency == "USD":
            quote_to_usd = 1.0
            conversion_quote = None
        else:
            conversion_quote = quote if conversion_symbol == normalized_symbol else _fresh_quote(
                conn, conversion_symbol, provider_id, broker_label
            )
            quote_to_usd = 1.0 / conversion_quote["mid"]

        sizing = calculate_size_from_prices(
            symbol=normalized_symbol,
            side=normalized_side,
            entry_price=entry_reference,
            stop_loss_price=stop_loss_price,
            account_equity_usd=account_equity_usd,
            risk_percent=risk_percent,
            quote_to_usd_rate=quote_to_usd,
        )
        preflight = evaluate_paper_entry(
            symbol=normalized_symbol,
            side=normalized_side,
            quantity_units=sizing["quantity_units"],
            conn=conn,
        )

    return {
        **sizing,
        "quote_source": {
            "provider_id": provider_id,
            "broker_label": broker_label,
            "event_time": quote["event_time"],
            "age_seconds": quote["age_seconds"],
            "tick_id": quote["tick_id"],
            "bid": quote["bid"],
            "ask": quote["ask"],
        },
        "conversion_source": (
            {"symbol": conversion_symbol or normalized_symbol,
             "mid": conversion_quote["mid"], "age_seconds": conversion_quote["age_seconds"],
             "tick_id": conversion_quote["tick_id"]}
            if conversion_quote is not None else {"symbol": "USD", "rate": 1.0, "method": "identity"}
        ),
        "position_preflight_approved": bool(preflight["approved"]),
        "position_preflight_reasons": preflight["reasons"],
        "live_quote_based": True,
        "simulated_only": True,
        "live_trading_enabled": False,
        "limitations": [
            "The stop price is used only for this sizing calculation; it is not attached to a paper position or auto-executed.",
            "The calculation excludes additional slippage, commission, gaps and financing.",
            "USD account equity is entered manually and is not read from MT5 or a broker account.",
            "Quote-currency conversion uses the active broker's latest fresh USD cross quote where required.",
            "A passing preflight is not an order; the existing paper-entry route rechecks portfolio limits.",
        ],
    }
