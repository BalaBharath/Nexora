"""Free, offline contract-volume and margin calculator using operator-supplied broker terms."""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_DOWN
from typing import Any

from ..domain.instruments import get_instrument


def _positive(name: str, value: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite positive number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return parsed


def calculate_contract_margin(*, symbol: str, lots: float, contract_size_units: float,
                               minimum_lots: float, lot_step: float, leverage: float,
                               reference_price: float, quote_to_usd_rate: float,
                               account_equity_usd: float, existing_margin_used_usd: float = 0.0,
                               max_margin_usage_pct: float = 50.0) -> dict[str, Any]:
    """Estimate USD margin; all contract and FX conversion inputs are explicit assumptions."""
    instrument = get_instrument(symbol)
    if not instrument:
        raise ValueError(f"Unsupported Forex pair: {symbol}")
    requested_lots = _positive("lots", lots)
    if requested_lots > 1000:
        raise ValueError("lots must not exceed 1000")
    contract = _positive("contract_size_units", contract_size_units)
    minimum = _positive("minimum_lots", minimum_lots)
    step = _positive("lot_step", lot_step)
    if step < 1e-6:
        raise ValueError("lot_step must be at least 0.000001 lots")
    if minimum < step:
        raise ValueError("minimum_lots cannot be smaller than lot_step")
    lev = _positive("leverage", leverage)
    price = _positive("reference_price", reference_price)
    quote_rate = _positive("quote_to_usd_rate", quote_to_usd_rate)
    equity = _positive("account_equity_usd", account_equity_usd)
    used = float(existing_margin_used_usd)
    if not math.isfinite(used) or used < 0:
        raise ValueError("existing_margin_used_usd must be finite and non-negative")
    max_usage = float(max_margin_usage_pct)
    if not math.isfinite(max_usage) or not 1 <= max_usage <= 100:
        raise ValueError("max_margin_usage_pct must be between 1 and 100")

    requested = Decimal(str(requested_lots))
    step_d = Decimal(str(step))
    minimum_d = Decimal(str(minimum))
    minimum_steps = minimum_d / step_d
    if minimum_steps != minimum_steps.to_integral_value():
        raise ValueError("minimum_lots must be an exact multiple of lot_step")
    rounded = (requested / step_d).to_integral_value(rounding=ROUND_DOWN) * step_d
    normalized_lots = float(rounded)
    reasons: list[str] = []
    if normalized_lots + 1e-12 < minimum:
        reasons.append(f"Rounded volume {normalized_lots:g} is below the configured minimum {minimum:g} lots.")
    units = normalized_lots * contract
    quote_notional = units * price
    notional_usd = quote_notional * quote_rate
    required_margin = notional_usd / lev
    total_margin = used + required_margin
    free_margin = equity - total_margin
    margin_usage = total_margin / equity * 100.0
    derived = (units, quote_notional, notional_usd, required_margin, total_margin, free_margin, margin_usage)
    if not all(math.isfinite(value) for value in derived):
        raise ValueError("The supplied assumptions produce an out-of-range margin estimate.")
    if free_margin < -1e-8:
        reasons.append("Insufficient simulated free margin for this volume.")
    if margin_usage > max_usage + 1e-9:
        reasons.append(f"Estimated margin usage {margin_usage:.2f}% exceeds the configured {max_usage:.2f}% ceiling.")
    return {
        "symbol": instrument["symbol"], "base_currency": instrument["base"],
        "quote_currency": instrument["quote"], "requested_lots": requested_lots,
        "normalized_lots": normalized_lots, "contract_size_units": contract,
        "quantity_units": units, "reference_price": price,
        "quote_to_usd_rate": quote_rate, "notional_quote_currency": quote_notional,
        "notional_usd_estimate": notional_usd, "leverage_assumption": lev,
        "required_margin_usd_estimate": required_margin,
        "existing_margin_used_usd": used, "total_margin_used_usd_estimate": total_margin,
        "free_margin_usd_estimate": free_margin, "margin_usage_pct_estimate": margin_usage,
        "max_margin_usage_pct": max_usage, "approved": not reasons,
        "reasons": reasons or ["The proposal passes the supplied offline contract and margin assumptions."],
        "assumption_scope": "Operator-supplied contract size, lot minimum/step, leverage, reference price and quote-to-USD conversion. Not verified against broker metadata.",
        "creates_order": False, "reads_broker_account": False,
        "live_trading_enabled": False,
    }
