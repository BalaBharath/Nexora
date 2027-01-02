"""Unified Live-Paper mark-to-market currency exposure.

This is a read-only view across the legacy Live-Paper ledger and Build 5.4's
shared paper ledger. Historical-Paper and real broker accounts are excluded.
All marks and USD conversions must come from the currently connected broker;
missing, stale, or mismatched source data withholds the aggregate totals.
"""
from __future__ import annotations

import math
from typing import Any

from ..core.database import db_session
from .live_paper import _current_source, _quote
from .paper_currency_exposure import (
    BASE_TO_USD_PAIR,
    USD_TO_QUOTE_PAIR,
    calculate_currency_exposure_units,
)


def combine_live_position_rows(
    *,
    legacy_positions: list[dict[str, Any]],
    unified_positions: list[dict[str, Any]],
    source: tuple[str, str],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Normalize both Live-Paper ledgers and reject mixed/unknown quote sources."""
    normalized: list[dict[str, Any]] = []
    errors: list[str] = []
    for ledger, rows in (
        ("LEGACY_LIVE_PAPER", legacy_positions),
        ("UNIFIED_PAPER_ENGINE", unified_positions),
    ):
        for raw in rows:
            row = dict(raw)
            position_id = str(row.get("position_id") or "unknown")
            symbol = str(row.get("symbol") or "").upper().replace("/", "").strip()
            side = str(row.get("side") or "").upper()
            provider_id = str(row.get("provider_id") or "")
            broker_label = str(row.get("broker_label") or "")
            try:
                quantity = float(row.get("quantity_units"))
            except (TypeError, ValueError, OverflowError):
                quantity = float("nan")
            if not symbol or side not in {"LONG", "SHORT"} or not math.isfinite(quantity) or quantity <= 0:
                errors.append(f"{ledger} position {position_id} has invalid symbol, side, or open quantity.")
                continue
            if (provider_id, broker_label) != source:
                errors.append(
                    f"{ledger} position {position_id} is pinned to {provider_id or 'unknown'} / "
                    f"{broker_label or 'unknown'}, not the connected source."
                )
                continue
            normalized.append({
                **row,
                "symbol": symbol,
                "side": side,
                "quantity_units": quantity,
                "provider_id": provider_id,
                "broker_label": broker_label,
                "ledger": ledger,
            })
    return normalized, errors


def _usd_conversion(
    currency: str,
    quote_cache: dict[str, dict[str, Any]],
    conn,
    source: tuple[str, str],
) -> tuple[float, dict[str, Any]]:
    if currency == "USD":
        return 1.0, {"symbol": "USD", "rate": 1.0, "method": "IDENTITY"}
    if currency in BASE_TO_USD_PAIR:
        symbol, direction = BASE_TO_USD_PAIR[currency], "DIRECT"
    elif currency in USD_TO_QUOTE_PAIR:
        symbol, direction = USD_TO_QUOTE_PAIR[currency], "INVERSE"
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
    return rate, {
        "symbol": symbol,
        "rate": rate,
        "method": direction,
        "tick_id": quote.get("tick_id"),
        "event_time": quote.get("event_time"),
        "age_seconds": quote.get("age_seconds"),
    }


def _incomplete(source: tuple[str, str], count: int, errors: list[str], reason: str) -> dict[str, Any]:
    return {
        "status": "INCOMPLETE",
        "complete": False,
        "provider_id": source[0],
        "broker_label": source[1],
        "open_position_count": count,
        "errors": errors,
        "reason": reason,
        "scope": "LEGACY_AND_UNIFIED_LIVE_PAPER",
        "historical_paper_included": False,
        "live_trading_enabled": False,
    }


def unified_currency_exposure_snapshot() -> dict[str, Any]:
    """Mark every open Live-Paper position using one fresh connected-broker source."""
    from .live_paper import _ensure_schema as ensure_legacy_schema
    from .unified_paper import _ensure_schema as ensure_unified_schema

    try:
        source = _current_source()
    except Exception as exc:
        return {
            "status": "UNAVAILABLE", "complete": False,
            "reason": f"Unable to identify the active MT5 source: {str(exc)[:300]}",
            "scope": "LEGACY_AND_UNIFIED_LIVE_PAPER",
            "historical_paper_included": False,
            "live_trading_enabled": False,
        }
    if source is None:
        return {
            "status": "UNAVAILABLE", "complete": False,
            "reason": "Connect the MT5 adapter before calculating Live-Paper currency exposure.",
            "scope": "LEGACY_AND_UNIFIED_LIVE_PAPER",
            "historical_paper_included": False,
            "live_trading_enabled": False,
        }

    ensure_legacy_schema()
    ensure_unified_schema()
    with db_session() as conn:
        legacy = [dict(row) for row in conn.execute(
            """SELECT position_id,symbol,side,quantity_units,entry_price,
                      provider_id,broker_label
               FROM live_paper_positions WHERE status='OPEN' ORDER BY opened_at,position_id"""
        ).fetchall()]
        unified = [dict(row) for row in conn.execute(
            """SELECT position_id,symbol,side,open_quantity_units AS quantity_units,
                      average_entry_price AS entry_price,provider_id,broker_label
               FROM paper_engine_positions
               WHERE mode='LIVE_PAPER' AND status!='CLOSED' AND open_quantity_units>0
               ORDER BY opened_at,position_id"""
        ).fetchall()]
        positions, source_errors = combine_live_position_rows(
            legacy_positions=legacy, unified_positions=unified, source=source,
        )
        if source_errors:
            return _incomplete(
                source, len(legacy) + len(unified), source_errors,
                "One or more open positions are not attributable to the connected broker source; totals are withheld.",
            )
        if not positions:
            return {
                "status": "READY", "complete": True,
                "provider_id": source[0], "broker_label": source[1],
                "open_position_count": 0, "legacy_position_count": 0,
                "unified_position_count": 0,
                "currency_exposures": [], "gross_exposure_usd": 0.0,
                "net_currency_exposure_usd": 0.0, "positions": [],
                "method": "NO_OPEN_LIVE_PAPER_POSITIONS",
                "scope": "LEGACY_AND_UNIFIED_LIVE_PAPER",
                "historical_paper_included": False,
                "live_trading_enabled": False,
            }

        quote_cache: dict[str, dict[str, Any]] = {}
        quote_errors: list[str] = []
        for symbol in sorted({str(item["symbol"]) for item in positions}):
            try:
                quote_cache[symbol] = _quote(conn, symbol, *source)
            except Exception as exc:
                quote_errors.append(f"{symbol}: {str(exc)[:250]}")
        if quote_errors:
            return _incomplete(
                source, len(positions), quote_errors,
                "At least one position mark is missing, stale, or invalid; aggregate exposure is withheld.",
            )

        mid_by_symbol = {
            symbol: (float(quote["bid"]) + float(quote["ask"])) / 2.0
            for symbol, quote in quote_cache.items()
        }
        try:
            balances = calculate_currency_exposure_units(
                positions=positions, mid_by_symbol=mid_by_symbol,
            )
        except (TypeError, ValueError, OverflowError) as exc:
            return _incomplete(source, len(positions), [str(exc)], "Currency-unit exposure calculation failed; totals are withheld.")

        exposures: list[dict[str, Any]] = []
        conversion_errors: list[str] = []
        for currency, signed_units in balances.items():
            try:
                rate, conversion_source = _usd_conversion(currency, quote_cache, conn, source)
                usd_value = signed_units * rate
                exposures.append({
                    "currency": currency,
                    "signed_units": round(signed_units, 8),
                    "usd_conversion_rate": round(rate, 12),
                    "signed_exposure_usd": round(usd_value, 8),
                    "absolute_exposure_usd": round(abs(usd_value), 8),
                    "conversion_source": conversion_source,
                })
            except Exception as exc:
                conversion_errors.append(f"{currency}: {str(exc)[:250]}")
        if conversion_errors:
            return _incomplete(
                source, len(positions), conversion_errors,
                "At least one currency cannot be converted to USD using a fresh same-source quote; totals are withheld.",
            )

        marks = []
        for position in positions:
            quote = quote_cache[position["symbol"]]
            marks.append({
                "position_id": position["position_id"],
                "ledger": position["ledger"],
                "symbol": position["symbol"],
                "side": position["side"],
                "quantity_units": position["quantity_units"],
                "mark_mid": round(mid_by_symbol[position["symbol"]], 10),
                "quote_age_seconds": quote.get("age_seconds"),
                "quote_tick_id": quote.get("tick_id"),
            })

    return {
        "status": "READY", "complete": True,
        "provider_id": source[0], "broker_label": source[1],
        "open_position_count": len(positions),
        "legacy_position_count": sum(item["ledger"] == "LEGACY_LIVE_PAPER" for item in positions),
        "unified_position_count": sum(item["ledger"] == "UNIFIED_PAPER_ENGINE" for item in positions),
        "currency_exposures": exposures,
        "gross_exposure_usd": round(sum(item["absolute_exposure_usd"] for item in exposures), 8),
        "net_currency_exposure_usd": round(sum(item["signed_exposure_usd"] for item in exposures), 8),
        "positions": marks,
        "method": "Signed base/quote currency legs marked and converted with fresh quotes from the connected broker source.",
        "scope": "LEGACY_AND_UNIFIED_LIVE_PAPER",
        "historical_paper_included": False,
        "limitations": [
            "This is a currency-notional exposure view, not VaR, margin, liquidation value, or a risk forecast.",
            "It excludes financing, swaps, spread liquidation costs, and future price movement.",
            "All position marks and required USD conversion quotes must be fresh and from the same connected broker source.",
            "Historical-Paper and real broker accounts are excluded.",
        ],
        "live_trading_enabled": False,
    }
