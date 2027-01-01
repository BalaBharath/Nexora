"""Conservative portfolio concentration checks for simulated Forex positions.

This first risk layer intentionally uses only directly comparable limits:
maximum concurrent positions and maximum one open position per pair. It does
not add unlike currency notionals, estimate account-currency risk, or imply a
margin/risk-of-ruin calculation.
"""
from __future__ import annotations

from typing import Any

from ..core.database import db_session
from ..domain.instruments import get_instrument
from .paper_circuit_breakers import evaluate_paper_circuit_breakers

MAX_OPEN_POSITIONS = 5
MAX_OPEN_POSITIONS_PER_SYMBOL = 1


def _open_positions(conn) -> list[dict[str, Any]]:
    try:
        rows = conn.execute(
            """SELECT position_id, symbol, side, quantity_units, entry_price,
                      opened_at, provider_id, broker_label
               FROM live_paper_positions WHERE status='OPEN'
               ORDER BY opened_at, position_id"""
        ).fetchall()
    except Exception as exc:
        if "no such table" in str(exc).lower():
            return []
        raise
    return [dict(row) for row in rows]


def portfolio_risk_snapshot() -> dict[str, Any]:
    """Return current open-position concentration and the active policy."""
    with db_session() as conn:
        positions = _open_positions(conn)
    by_symbol: dict[str, int] = {}
    for item in positions:
        symbol = str(item["symbol"]).upper()
        by_symbol[symbol] = by_symbol.get(symbol, 0) + 1
    return {
        "mode": "LIVE_PAPER_ONLY",
        "policy": {
            "max_open_positions": MAX_OPEN_POSITIONS,
            "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,
            "policy_type": "CONSERVATIVE_CONCENTRATION_GUARD",
        },
        "open_position_count": len(positions),
        "remaining_position_slots": max(0, MAX_OPEN_POSITIONS - len(positions)),
        "positions_by_symbol": by_symbol,
        "open_positions": positions,
        "live_trading_enabled": False,
        "limitations": [
            "Counts positions; does not convert currency exposures into a common account currency.",
            "Does not model leverage, margin, stop distance, daily loss, drawdown or financing.",
            "One open position per pair is a concentration guard, not a complete portfolio risk model.",
            "Applies only to the live-quote paper ledger; historical paper and broker accounts are separate.",
        ],
    }


def evaluate_paper_entry(*, symbol: str, side: str, quantity_units: float,
                         conn=None) -> dict[str, Any]:
    """Evaluate a proposed simulated entry against the conservative limits."""
    symbol = str(symbol).upper().replace("/", "").strip()
    side = str(side).upper().strip()
    quantity = float(quantity_units)
    if not get_instrument(symbol):
        raise ValueError(f"Unknown Forex pair: {symbol}")
    if side not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")
    if not 0 < quantity <= 1_000_000_000:
        raise ValueError("quantity_units must be greater than zero and no more than 1,000,000,000")

    if conn is None:
        with db_session() as owned_connection:
            positions = _open_positions(owned_connection)
            circuit_breaker = evaluate_paper_circuit_breakers(conn=owned_connection)
    else:
        positions = _open_positions(conn)
        circuit_breaker = evaluate_paper_circuit_breakers(conn=conn)

    same_symbol = [item for item in positions if str(item["symbol"]).upper() == symbol]
    reasons: list[str] = []
    if len(positions) >= MAX_OPEN_POSITIONS:
        reasons.append(f"Portfolio position limit reached ({MAX_OPEN_POSITIONS}).")
    if len(same_symbol) >= MAX_OPEN_POSITIONS_PER_SYMBOL:
        reasons.append(f"An open {symbol} position already exists; the per-pair limit is {MAX_OPEN_POSITIONS_PER_SYMBOL}.")
    if not circuit_breaker["approved"]:
        reasons.extend(circuit_breaker["reasons"])
    return {
        "approved": not reasons,
        "symbol": symbol,
        "side": side,
        "quantity_units": quantity,
        "open_position_count": len(positions),
        "same_symbol_open_positions": len(same_symbol),
        "policy": {
            "max_open_positions": MAX_OPEN_POSITIONS,
            "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,
        },
        "circuit_breaker": circuit_breaker,
        "reasons": reasons or ["The proposal passes the configured concentration and circuit-breaker checks."],
        "simulated_only": True,
        "live_trading_enabled": False,
    }
