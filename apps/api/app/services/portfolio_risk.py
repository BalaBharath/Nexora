"""Conservative portfolio concentration checks for simulated Forex positions.

The live risk gate combines the legacy Live-Paper ledger with Build 5.4's
unified Live-Paper ledger. Historical replay books are deliberately excluded.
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


def _unified_live_positions(conn) -> list[dict[str, Any]]:
    if not callable(getattr(conn, "execute", None)):
        return []
    try:
        rows = conn.execute(
            """SELECT position_id, symbol, side, quantity_units, average_entry_price AS entry_price,
                      opened_at, provider_id, broker_label
               FROM paper_engine_positions
               WHERE mode='LIVE_PAPER' AND status!='CLOSED'
               ORDER BY opened_at, position_id"""
        ).fetchall()
    except Exception as exc:
        if "no such table" in str(exc).lower():
            return []
        raise
    return [dict(row) for row in rows]


def _pending_live_entries(conn) -> list[dict[str, Any]]:
    if not callable(getattr(conn, "execute", None)):
        return []
    try:
        rows = conn.execute(
            """SELECT order_id AS position_id, symbol, side, requested_quantity AS quantity_units,
                      NULL AS entry_price, created_at AS opened_at, provider_id, broker_label
               FROM paper_engine_orders
               WHERE mode='LIVE_PAPER' AND purpose='ENTRY'
                 AND status IN ('SUBMITTED','ACCEPTED','PARTIALLY_FILLED')
                 AND position_id IS NULL
               ORDER BY created_at, order_id"""
        ).fetchall()
    except Exception as exc:
        if "no such table" in str(exc).lower():
            return []
        raise
    return [dict(row) for row in rows]


def _combined_positions(conn) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    # A partially filled unified entry already has a unified position, so the
    # pending query intentionally includes only orders with no position_id.
    legacy = _open_positions(conn)
    unified = _unified_live_positions(conn)
    pending = _pending_live_entries(conn)
    return legacy + unified, pending


def portfolio_risk_snapshot() -> dict[str, Any]:
    """Return the unified live position concentration and pending-entry policy view."""
    with db_session() as conn:
        positions, pending = _combined_positions(conn)
    active = positions + pending
    by_symbol: dict[str, int] = {}
    for item in active:
        symbol = str(item["symbol"]).upper()
        by_symbol[symbol] = by_symbol.get(symbol, 0) + 1
    from .paper_currency_exposure import currency_exposure_snapshot
    return {
        "mode": "LIVE_PAPER_ONLY",
        "policy": {
            "max_open_positions": MAX_OPEN_POSITIONS,
            "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,
            "policy_type": "CONSERVATIVE_CONCENTRATION_GUARD",
        },
        "open_position_count": len(positions),
        "pending_entry_count": len(pending),
        "counted_exposure_slots": len(active),
        "remaining_position_slots": max(0, MAX_OPEN_POSITIONS - len(active)),
        "positions_by_symbol": by_symbol,
        "open_positions": positions,
        "pending_entries": pending,
        "currency_exposure": currency_exposure_snapshot(),
        "live_trading_enabled": False,
        "limitations": [
            "Concentration counters count positions and unfilled entry orders; marked signed currency balances are reported separately in currency_exposure.",
            "Does not model leverage, margin, stop distance, daily loss, drawdown or financing.",
            "One open or pending entry per pair is a concentration guard, not a complete portfolio risk model.",
            "Only Live-Paper positions count; Historical-Paper replay books are isolated by run and excluded.",
        ],
    }


def evaluate_paper_entry(*, symbol: str, side: str, quantity_units: float,
                         conn=None) -> dict[str, Any]:
    """Evaluate a proposed simulated Live-Paper entry against conservative limits."""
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
            positions, pending = _combined_positions(owned_connection)
            circuit_breaker = evaluate_paper_circuit_breakers(conn=owned_connection)
    else:
        positions, pending = _combined_positions(conn)
        circuit_breaker = evaluate_paper_circuit_breakers(conn=conn)

    counted = positions + pending
    same_symbol = [item for item in counted if str(item["symbol"]).upper() == symbol]
    reasons: list[str] = []
    if len(counted) >= MAX_OPEN_POSITIONS:
        reasons.append(f"Portfolio position limit reached ({MAX_OPEN_POSITIONS}), including pending entries.")
    if len(same_symbol) >= MAX_OPEN_POSITIONS_PER_SYMBOL:
        reasons.append(f"An open {symbol} position already exists or a pending {symbol} entry exists; the per-pair limit is {MAX_OPEN_POSITIONS_PER_SYMBOL}.")
    if not circuit_breaker["approved"]:
        reasons.extend(circuit_breaker["reasons"])
    return {
        "approved": not reasons,
        "symbol": symbol,
        "side": side,
        "quantity_units": quantity,
        "open_position_count": len(positions),
        "pending_entry_count": len(pending),
        "counted_exposure_slots": len(counted),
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
