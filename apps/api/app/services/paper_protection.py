"""User-triggered protective levels for the live-quote paper ledger only."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from ..core.database import db_session
from ..domain.instruments import get_instrument
from .live_paper import _current_source, _quote, close_live_paper_position

PROTECTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_paper_protection (
    position_id TEXT PRIMARY KEY,
    stop_loss_price REAL,
    take_profit_price REAL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    triggered_at TEXT,
    trigger_reason TEXT,
    trigger_quote_tick_id TEXT,
    exit_fill_id TEXT,
    FOREIGN KEY(position_id) REFERENCES live_paper_positions(position_id)
);
CREATE TABLE IF NOT EXISTS live_paper_protection_events (
    event_id TEXT PRIMARY KEY,
    position_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_time TEXT NOT NULL,
    quote_tick_id TEXT,
    trigger_price REAL,
    stop_loss_price REAL,
    take_profit_price REAL,
    exit_fill_id TEXT,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_paper_protection_events_time
    ON live_paper_protection_events(event_time DESC);
CREATE TRIGGER IF NOT EXISTS live_paper_protection_events_no_update
    BEFORE UPDATE ON live_paper_protection_events
    BEGIN SELECT RAISE(ABORT, 'live_paper_protection_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS live_paper_protection_events_no_delete
    BEFORE DELETE ON live_paper_protection_events
    BEGIN SELECT RAISE(ABORT, 'live_paper_protection_events are append-only'); END;
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_protection_schema(conn=None) -> None:
    # The paper-position table is created by the existing service; preserve it.
    from .live_paper import _ensure_schema
    _ensure_schema()
    if conn is not None:
        conn.executescript(PROTECTION_SCHEMA)
        return
    with db_session() as owned:
        owned.executescript(PROTECTION_SCHEMA)


def _finite_optional(name: str, value: float | None) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite positive number") from exc
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return result


def protection_trigger(*, side: str, bid: float, ask: float,
                       stop_loss_price: float | None,
                       take_profit_price: float | None) -> dict[str, Any]:
    """Return the first paper exit trigger using the executable quote side."""
    normalized = str(side).upper()
    if normalized not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")
    if not all(math.isfinite(float(v)) and float(v) > 0 for v in (bid, ask)) or ask < bid:
        raise ValueError("A valid positive two-sided quote is required")
    executable = float(bid) if normalized == "LONG" else float(ask)
    stop = _finite_optional("stop_loss_price", stop_loss_price)
    target = _finite_optional("take_profit_price", take_profit_price)
    if normalized == "LONG":
        reason = "STOP_LOSS" if stop is not None and executable <= stop else None
        if reason is None and target is not None and executable >= target:
            reason = "TAKE_PROFIT"
    else:
        reason = "STOP_LOSS" if stop is not None and executable >= stop else None
        if reason is None and target is not None and executable <= target:
            reason = "TAKE_PROFIT"
    return {"triggered": reason is not None, "reason": reason,
            "executable_price": executable,
            "price_side": "BID" if normalized == "LONG" else "ASK"}


def list_protections() -> dict[str, Any]:
    ensure_protection_schema()
    with db_session() as conn:
        rows = conn.execute(
            """SELECT p.position_id,p.symbol,p.side,p.quantity_units,p.entry_price,
                      p.opened_at,p.status AS position_status,p.broker_label,
                      r.stop_loss_price,r.take_profit_price,r.status AS protection_status,
                      r.updated_at,r.triggered_at,r.trigger_reason,r.exit_fill_id
               FROM live_paper_positions p
               LEFT JOIN live_paper_protection r ON r.position_id=p.position_id
               WHERE p.status='OPEN' ORDER BY p.opened_at,p.position_id"""
        ).fetchall()
    return {"items": [dict(row) for row in rows], "mode": "LIVE_PAPER_ONLY",
            "background_monitoring": False, "live_trading_enabled": False}


def set_protection(*, position_id: str, stop_loss_price: float | None,
                   take_profit_price: float | None) -> dict[str, Any]:
    stop = _finite_optional("stop_loss_price", stop_loss_price)
    target = _finite_optional("take_profit_price", take_profit_price)
    if stop is None and target is None:
        raise ValueError("Provide at least one protective stop-loss or take-profit level")
    ensure_protection_schema()
    source = _current_source()
    if source is None:
        raise ValueError("Connect the original MT5 broker before setting paper protection")
    now = _now()
    with db_session() as conn:
        position = conn.execute(
            "SELECT * FROM live_paper_positions WHERE position_id=? AND status='OPEN'",
            (position_id,),
        ).fetchone()
        if position is None:
            raise ValueError("Open live-paper position not found")
        if (str(position["provider_id"]), str(position["broker_label"])) != source:
            raise ValueError("Reconnect the same broker source that opened this paper position")
        quote = _quote(conn, position["symbol"], *source)
        side = str(position["side"]).upper()
        executable = quote["bid"] if side == "LONG" else quote["ask"]
        if side == "LONG":
            if stop is not None and stop >= executable:
                raise ValueError("LONG stop-loss must be below the current bid")
            if target is not None and target <= executable:
                raise ValueError("LONG take-profit must be above the current bid")
        else:
            if stop is not None and stop <= executable:
                raise ValueError("SHORT stop-loss must be above the current ask")
            if target is not None and target >= executable:
                raise ValueError("SHORT take-profit must be below the current ask")
        existing = conn.execute(
            "SELECT status FROM live_paper_protection WHERE position_id=?", (position_id,)
        ).fetchone()
        if existing and existing["status"] != "ACTIVE":
            raise ValueError("Protection has already triggered or been cancelled for this position")
        conn.execute(
            """INSERT INTO live_paper_protection
               (position_id,stop_loss_price,take_profit_price,status,created_at,updated_at)
               VALUES(?,?,?,'ACTIVE',?,?)
               ON CONFLICT(position_id) DO UPDATE SET
                 stop_loss_price=excluded.stop_loss_price,
                 take_profit_price=excluded.take_profit_price,updated_at=excluded.updated_at""",
            (position_id, stop, target, now, now),
        )
        import json
        from uuid import uuid4
        conn.execute(
            """INSERT INTO live_paper_protection_events
               (event_id,position_id,event_type,event_time,quote_tick_id,trigger_price,
                stop_loss_price,take_profit_price,exit_fill_id,payload_json)
               VALUES(?,?, 'LEVELS_SET', ?, ?, ?, ?, ?, NULL, ?)""",
            (str(uuid4()), position_id, now, quote["tick_id"], executable, stop, target,
             json.dumps({"broker_label": source[1], "symbol": position["symbol"]}, sort_keys=True)),
        )
    return {"position_id": position_id, "stop_loss_price": stop,
            "take_profit_price": target, "status": "ACTIVE",
            "quote_source": {"broker_label": source[1], "tick_id": quote["tick_id"],
                             "event_time": quote["event_time"], "executable_price": executable},
            "live_trading_enabled": False}


def check_and_execute_protection(*, position_id: str, slippage_bps: float,
                                 commission_bps_per_side: float) -> dict[str, Any]:
    """On an explicit user request, close a paper position if a level was crossed."""
    slip, commission = float(slippage_bps), float(commission_bps_per_side)
    if not (math.isfinite(slip) and 0 <= slip <= 1000):
        raise ValueError("slippage_bps must be between 0 and 1000")
    if not (math.isfinite(commission) and 0 <= commission <= 1000):
        raise ValueError("commission_bps_per_side must be between 0 and 1000")
    ensure_protection_schema()
    source = _current_source()
    if source is None:
        raise ValueError("Connect the original MT5 broker before checking paper protection")
    with db_session() as conn:
        row = conn.execute(
            """SELECT p.*,r.stop_loss_price,r.take_profit_price,r.status AS protection_status,
                      r.trigger_reason,r.exit_fill_id
               FROM live_paper_positions p
               JOIN live_paper_protection r ON r.position_id=p.position_id
               WHERE p.position_id=?""", (position_id,),
        ).fetchone()
        if row is None:
            raise ValueError("No protective levels are configured for this position")
        if row["protection_status"] == "TRIGGERED":
            return {"triggered": True, "reason": row["trigger_reason"],
                    "already_executed": True, "exit_fill_id": row["exit_fill_id"],
                    "live_trading_enabled": False}
        if row["status"] != "OPEN" or row["protection_status"] != "ACTIVE":
            raise ValueError("The position is not open with active protection")
        if (str(row["provider_id"]), str(row["broker_label"])) != source:
            raise ValueError("Reconnect the same broker source that opened this paper position")
        quote = _quote(conn, row["symbol"], *source)
        trigger = protection_trigger(
            side=row["side"], bid=quote["bid"], ask=quote["ask"],
            stop_loss_price=row["stop_loss_price"], take_profit_price=row["take_profit_price"],
        )
        if not trigger["triggered"]:
            return {"triggered": False, "reason": None, "position_id": position_id,
                    "executable_price": trigger["executable_price"],
                    "price_side": trigger["price_side"], "quote_tick_id": quote["tick_id"],
                    "quote_age_seconds": quote["age_seconds"], "live_trading_enabled": False}
        trigger_reason = str(trigger["reason"])
        trigger_tick_id = str(quote["tick_id"])
        trigger_price = float(trigger["executable_price"])

    # Existing close logic re-reads a fresh quote and applies adverse slippage/commission.
    from .live_paper import close_live_paper_position
    result = close_live_paper_position(
        position_id=position_id, slippage_bps=slip,
        commission_bps_per_side=commission,
        idempotency_key=f"protection-{position_id}-{trigger_reason.lower()}",
    )
    fill = result.get("fill", {})
    now = _now()
    import json
    from uuid import uuid4
    with db_session() as conn:
        conn.execute(
            """UPDATE live_paper_protection SET status='TRIGGERED',triggered_at=?,
               trigger_reason=?,trigger_quote_tick_id=?,exit_fill_id=?,updated_at=?
               WHERE position_id=? AND status='ACTIVE'""",
            (now, trigger_reason, trigger_tick_id, fill.get("fill_id"), now, position_id),
        )
        conn.execute(
            """INSERT INTO live_paper_protection_events
               (event_id,position_id,event_type,event_time,quote_tick_id,trigger_price,
                stop_loss_price,take_profit_price,exit_fill_id,payload_json)
               VALUES(?,?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid4()), position_id, trigger_reason, now, trigger_tick_id,
             trigger_price, row["stop_loss_price"], row["take_profit_price"],
             fill.get("fill_id"), json.dumps({"exit_fill_replayed": bool(result.get("replayed")),
             "slippage_bps": slip, "commission_bps_per_side": commission}, sort_keys=True)),
        )
    return {"triggered": True, "reason": trigger_reason, "already_executed": False,
            "trigger_price": trigger_price, "trigger_quote_tick_id": trigger_tick_id,
            "fill": fill, "simulated_only": True, "live_trading_enabled": False}
