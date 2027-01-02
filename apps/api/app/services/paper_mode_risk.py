"""Mode-aware entry risk checks for the shared simulated paper engine.

LIVE_PAPER keeps its account-wide concentration and realized-loss circuit breaker.
HISTORICAL_PAPER applies the same open-position slot limits inside one isolated
portfolio_key, so independent replay books never block one another.
"""
from __future__ import annotations

import math
from typing import Any

from ..core.database import db_session
from ..domain.instruments import get_instrument
from .portfolio_risk import MAX_OPEN_POSITIONS, MAX_OPEN_POSITIONS_PER_SYMBOL
_PENDING = ("SUBMITTED", "ACCEPTED", "PARTIALLY_FILLED")


def _historical_book_state(conn, portfolio_key: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read open positions and truly unpositioned pending entries in one replay book."""
    positions = [dict(row) for row in conn.execute(
        """SELECT position_id, symbol, side, open_quantity_units AS quantity_units,
                  opened_at, status, portfolio_key
           FROM paper_engine_positions
           WHERE mode='HISTORICAL_PAPER' AND portfolio_key=?
             AND status!='CLOSED' AND open_quantity_units>0
           ORDER BY opened_at, position_id""",
        (portfolio_key,),
    ).fetchall()]
    pending = [dict(row) for row in conn.execute(
        """SELECT o.order_id AS position_id, o.symbol, o.side,
                  o.requested_quantity-o.filled_quantity AS quantity_units,
                  o.created_at AS opened_at, o.status, o.portfolio_key
           FROM paper_engine_orders o
           LEFT JOIN paper_engine_positions p
             ON p.position_id=o.position_id AND p.mode=o.mode
           WHERE o.mode='HISTORICAL_PAPER' AND o.portfolio_key=?
             AND o.purpose='ENTRY' AND o.status IN ('SUBMITTED','ACCEPTED','PARTIALLY_FILLED')
             AND (o.position_id IS NULL OR p.position_id IS NULL
                  OR p.status='CLOSED' OR p.open_quantity_units<=0)
           ORDER BY o.created_at, o.order_id""",
        (portfolio_key,),
    ).fetchall()]
    return positions, pending


def _validate_entry(*, symbol: str, side: str, quantity_units: float) -> tuple[str, str, float]:
    normalized_symbol = str(symbol).upper().replace("/", "").strip()
    normalized_side = str(side).upper().strip()
    if get_instrument(normalized_symbol) is None:
        raise ValueError(f"Unknown Forex pair: {normalized_symbol}")
    if normalized_side not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")
    try:
        quantity = float(quantity_units)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("quantity_units must be a finite positive number") from exc
    if not math.isfinite(quantity) or not 0 < quantity <= 1_000_000_000:
        raise ValueError("quantity_units must be greater than zero and no more than 1,000,000,000")
    return normalized_symbol, normalized_side, quantity


def _evaluate_historical(*, symbol: str, side: str, quantity: float,
                         portfolio_key: str, conn) -> dict[str, Any]:
    positions, pending = _historical_book_state(conn, portfolio_key)
    active = positions + pending
    same_symbol = [item for item in active if str(item["symbol"]).upper() == symbol]
    reasons: list[str] = []
    if len(active) >= MAX_OPEN_POSITIONS:
        reasons.append(
            f"Historical-Paper portfolio position limit reached ({MAX_OPEN_POSITIONS}), including pending entries."
        )
    if len(same_symbol) >= MAX_OPEN_POSITIONS_PER_SYMBOL:
        reasons.append(
            f"An open {symbol} position or pending {symbol} entry already exists in this Historical-Paper portfolio; "
            f"the per-pair limit is {MAX_OPEN_POSITIONS_PER_SYMBOL}."
        )
    by_symbol: dict[str, int] = {}
    for item in active:
        key = str(item["symbol"]).upper()
        by_symbol[key] = by_symbol.get(key, 0) + 1
    return {
        "approved": not reasons,
        "mode": "HISTORICAL_PAPER",
        "scope": "ONE_HISTORICAL_PAPER_PORTFOLIO",
        "portfolio_key": portfolio_key,
        "symbol": symbol,
        "side": side,
        "quantity_units": quantity,
        "open_position_count": len(positions),
        "pending_entry_count": len(pending),
        "counted_exposure_slots": len(active),
        "same_symbol_open_positions": len(same_symbol),
        "positions_by_symbol": by_symbol,
        "policy": {
            "max_open_positions": MAX_OPEN_POSITIONS,
            "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,
            "policy_type": "MODE_AWARE_CONCENTRATION_GUARD",
            "scope": "PORTFOLIO_KEY_ISOLATED",
        },
        "reasons": reasons or ["The proposal passes this Historical-Paper portfolio's concentration checks."],
        "simulated_only": True,
        "live_trading_enabled": False,
    }


def evaluate_paper_entry_risk(*, mode: str, symbol: str, side: str,
                              quantity_units: float, portfolio_key: str = "default",
                              conn=None) -> dict[str, Any]:
    """Evaluate a new entry without mixing Live and Historical paper ledgers."""
    normalized_mode = str(mode).upper().strip()
    if normalized_mode not in {"LIVE_PAPER", "HISTORICAL_PAPER"}:
        raise ValueError("Only LIVE_PAPER and HISTORICAL_PAPER risk checks are supported.")
    normalized_symbol, normalized_side, quantity = _validate_entry(
        symbol=symbol, side=side, quantity_units=quantity_units,
    )
    normalized_portfolio = str(portfolio_key or "default").strip() or "default"
    if len(normalized_portfolio) > 128:
        raise ValueError("portfolio_key must be no longer than 128 characters")

    if normalized_mode == "LIVE_PAPER":
        from .portfolio_risk import evaluate_paper_entry
        result = evaluate_paper_entry(
            symbol=normalized_symbol, side=normalized_side,
            quantity_units=quantity, conn=conn,
        )
        return {**result, "mode": normalized_mode, "scope": "CONNECTED_LIVE_PAPER_ACCOUNT"}

    if conn is not None:
        return _evaluate_historical(
            symbol=normalized_symbol, side=normalized_side, quantity=quantity,
            portfolio_key=normalized_portfolio, conn=conn,
        )
    with db_session() as owned:
        return _evaluate_historical(
            symbol=normalized_symbol, side=normalized_side, quantity=quantity,
            portfolio_key=normalized_portfolio, conn=owned,
        )


def paper_mode_risk_snapshot(*, mode: str = "LIVE_PAPER",
                             portfolio_key: str = "default") -> dict[str, Any]:
    """Return read-only mode-specific exposure slots and applicable entry gates."""
    normalized_mode = str(mode).upper().strip()
    if normalized_mode not in {"LIVE_PAPER", "HISTORICAL_PAPER"}:
        raise ValueError("mode must be LIVE_PAPER or HISTORICAL_PAPER")
    normalized_portfolio = str(portfolio_key or "default").strip() or "default"
    if len(normalized_portfolio) > 128:
        raise ValueError("portfolio_key must be no longer than 128 characters")

    # Ensure paper ledgers exist before reading a snapshot. This is additive only.
    from .unified_paper import _ensure_schema
    _ensure_schema()

    if normalized_mode == "LIVE_PAPER":
        from .portfolio_risk import _combined_positions
        from .paper_circuit_breakers import evaluate_paper_circuit_breakers
        with db_session() as conn:
            positions, pending = _combined_positions(conn)
            breaker = evaluate_paper_circuit_breakers(conn=conn)
        active = positions + pending
        by_symbol: dict[str, int] = {}
        for item in active:
            key = str(item["symbol"]).upper()
            by_symbol[key] = by_symbol.get(key, 0) + 1
        reasons: list[str] = []
        if len(active) >= MAX_OPEN_POSITIONS:
            reasons.append(f"Live-Paper account position limit reached ({MAX_OPEN_POSITIONS}).")
        if not breaker.get("approved", True):
            reasons.extend(breaker.get("reasons", []))
        return {
            "mode": normalized_mode,
            "scope": "CONNECTED_LIVE_PAPER_ACCOUNT",
            "open_position_count": len(positions),
            "pending_entry_count": len(pending),
            "counted_exposure_slots": len(active),
            "positions_by_symbol": by_symbol,
            "policy": {
                "max_open_positions": MAX_OPEN_POSITIONS,
                "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,
                "policy_type": "MODE_AWARE_CONCENTRATION_GUARD",
                "scope": "ACCOUNT_WIDE_LEGACY_PLUS_UNIFIED",
            },
            "circuit_breaker": breaker,
            "entries_within_limits": not reasons,
            "reasons": reasons or ["The Live-Paper account passes its current portfolio and realized-risk checks."],
            "simulated_only": True,
            "live_trading_enabled": False,
        }

    with db_session() as conn:
        positions, pending = _historical_book_state(conn, normalized_portfolio)
    active = positions + pending
    by_symbol: dict[str, int] = {}
    for item in active:
        key = str(item["symbol"]).upper()
        by_symbol[key] = by_symbol.get(key, 0) + 1
    reasons = []
    if len(active) >= MAX_OPEN_POSITIONS:
        reasons.append(f"Historical-Paper portfolio position limit reached ({MAX_OPEN_POSITIONS}).")
    return {
        "mode": normalized_mode,
        "scope": "ONE_HISTORICAL_PAPER_PORTFOLIO",
        "portfolio_key": normalized_portfolio,
        "open_position_count": len(positions),
        "pending_entry_count": len(pending),
        "counted_exposure_slots": len(active),
        "positions_by_symbol": by_symbol,
        "policy": {
            "max_open_positions": MAX_OPEN_POSITIONS,
            "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,
            "policy_type": "MODE_AWARE_CONCENTRATION_GUARD",
            "scope": "PORTFOLIO_KEY_ISOLATED",
        },
        "entries_within_limits": not reasons,
        "reasons": reasons or ["This Historical-Paper portfolio passes its position-count limit."],
        "notes": [
            "Daily-loss and drawdown controls for OHLC historical simulations remain in historical_risk_controls.",
            "This shared-ledger snapshot does not calculate account-currency P&L or combine separate replay portfolios.",
        ],
        "simulated_only": True,
        "live_trading_enabled": False,
    }
