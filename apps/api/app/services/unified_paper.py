"""Common auditable paper order/position lifecycle for live and historical research.

LIVE_PAPER obtains quotes from the existing read-only MT5 bridge. HISTORICAL_PAPER
requires a timestamped, provider-scoped quote from the local archive. This module
has no broker order route; its orders and fills are simulations only.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from uuid import uuid4

from ..core import config
from ..core.database import db_session
from ..domain.instruments import get_instrument
from .event_store import utc_now

PAPER_ENGINE_VERSION = "5.8.0"
# NEXORA_BUILD_5_8_ORDER_LIFECYCLE
SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_engine_orders (
 order_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, request_sha256 TEXT NOT NULL,
 mode TEXT NOT NULL, purpose TEXT NOT NULL, position_id TEXT, decision_id TEXT,
 strategy_id TEXT, portfolio_key TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
 requested_quantity REAL NOT NULL, filled_quantity REAL NOT NULL, average_fill_price REAL,
 status TEXT NOT NULL, rejection_reason TEXT, decision_time TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, provider_id TEXT, broker_label TEXT,
 source_name TEXT, commission_bps_per_side REAL NOT NULL, slippage_bps_per_side REAL NOT NULL,
 stop_loss_price REAL, take_profit_price REAL, payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paper_engine_orders_created ON paper_engine_orders(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_paper_engine_orders_mode_status ON paper_engine_orders(mode,status,created_at DESC);
CREATE TABLE IF NOT EXISTS paper_engine_positions (
 position_id TEXT PRIMARY KEY, mode TEXT NOT NULL, order_id TEXT NOT NULL,
 strategy_id TEXT, portfolio_key TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
 quantity_units REAL NOT NULL, open_quantity_units REAL NOT NULL, average_entry_price REAL NOT NULL,
 entry_commission REAL NOT NULL, exit_commission REAL NOT NULL, realized_gross_pnl REAL NOT NULL,
 stop_loss_price REAL, take_profit_price REAL, status TEXT NOT NULL,
 provider_id TEXT, broker_label TEXT, source_name TEXT, opened_at TEXT NOT NULL,
 closed_at TEXT, payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paper_engine_positions_status ON paper_engine_positions(mode,status,opened_at DESC);
CREATE TABLE IF NOT EXISTS paper_engine_fills (
 fill_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, order_id TEXT NOT NULL,
 position_id TEXT NOT NULL, fill_type TEXT NOT NULL, mode TEXT NOT NULL,
 event_time TEXT NOT NULL, recorded_at TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
 quantity_units REAL NOT NULL, reference_bid REAL NOT NULL, reference_ask REAL NOT NULL,
 fill_price REAL NOT NULL, commission REAL NOT NULL, provider_id TEXT, broker_label TEXT,
 source_name TEXT, quote_id TEXT, slippage_bps_per_side REAL NOT NULL,
 commission_bps_per_side REAL NOT NULL, payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paper_engine_fills_order ON paper_engine_fills(order_id,event_time);
CREATE TABLE IF NOT EXISTS paper_engine_events (
 event_id TEXT PRIMARY KEY, order_id TEXT, position_id TEXT, mode TEXT NOT NULL,
 event_type TEXT NOT NULL, event_time TEXT NOT NULL, recorded_at TEXT NOT NULL,
 payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paper_engine_events_order ON paper_engine_events(order_id,event_time);
CREATE TRIGGER IF NOT EXISTS paper_engine_fills_no_update BEFORE UPDATE ON paper_engine_fills
 BEGIN SELECT RAISE(ABORT, 'paper_engine_fills are append-only'); END;
CREATE TRIGGER IF NOT EXISTS paper_engine_fills_no_delete BEFORE DELETE ON paper_engine_fills
 BEGIN SELECT RAISE(ABORT, 'paper_engine_fills are append-only'); END;
CREATE TRIGGER IF NOT EXISTS paper_engine_events_no_update BEFORE UPDATE ON paper_engine_events
 BEGIN SELECT RAISE(ABORT, 'paper_engine_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS paper_engine_events_no_delete BEFORE DELETE ON paper_engine_events
 BEGIN SELECT RAISE(ABORT, 'paper_engine_events are append-only'); END;
"""


def _ensure_schema() -> None:
    with db_session() as conn:
        conn.executescript(SCHEMA)


def _utc(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp with timezone") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include an explicit timezone")
    return parsed.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _number(value, field: str, low: float, high: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be a finite number") from exc
    if not math.isfinite(parsed) or not low <= parsed <= high:
        raise ValueError(f"{field} must be between {low:g} and {high:g}")
    return parsed


def _event(conn, *, order_id: str | None, position_id: str | None, mode: str,
           event_type: str, event_time: str, payload: dict) -> None:
    conn.execute(
        """INSERT INTO paper_engine_events
           (event_id,order_id,position_id,mode,event_type,event_time,recorded_at,payload_json)
           VALUES(?,?,?,?,?,?,?,?)""",
        (str(uuid4()), order_id, position_id, mode, event_type, event_time, utc_now(),
         json.dumps(payload, sort_keys=True)),
    )


def _live_source():
    # Obtain the terminal lock before opening a SQLite transaction. This matches
    # the existing recorder's lock order and avoids terminal/DB lock inversion.
    from .live_paper import _current_source
    return _current_source()


def _live_quote(conn, symbol: str, source: tuple[str, str]) -> dict:
    from .live_paper import _quote
    raw = _quote(conn, symbol, *source)
    return {
        "bid": float(raw["bid"]), "ask": float(raw["ask"]),
        "event_time": str(raw["event_time"]), "available_at": str(raw["event_time"]),
        "provider_id": str(raw["provider_id"]), "broker_label": str(raw["broker_label"]),
        "source_name": str(raw["provider_id"]), "quote_id": str(raw.get("tick_id") or ""),
        "quote_age_seconds": float(raw.get("age_seconds") or 0),
    }


def _historical_quote(quote: dict, *, order: dict | None = None) -> dict:
    if not isinstance(quote, dict):
        raise ValueError("Historical-Paper fills require an explicit archived bid/ask quote.")
    bid = _number(quote.get("bid"), "bid", 1e-12, 1e12)
    ask = _number(quote.get("ask"), "ask", 1e-12, 1e12)
    if ask < bid:
        raise ValueError("Historical quote ask must be greater than or equal to bid.")
    event_time = _iso(_utc(quote.get("event_time"), "quote.event_time"))
    available_at = _iso(_utc(quote.get("available_at") or quote.get("event_time"), "quote.available_at"))
    if available_at < event_time:
        raise ValueError("quote.available_at cannot precede quote.event_time")
    provider_id = str(quote.get("provider_id") or "").strip()
    source_name = str(quote.get("source_name") or "").strip()
    if not provider_id or not source_name:
        raise ValueError("Historical quotes require provider_id and source_name provenance.")
    if order:
        if order["provider_id"] and provider_id != order["provider_id"]:
            raise ValueError("Historical quote provider does not match the accepted order.")
        if order["source_name"] and source_name != order["source_name"]:
            raise ValueError("Historical quote source does not match the accepted order.")
    return {
        "bid": bid, "ask": ask, "event_time": event_time, "available_at": available_at,
        "provider_id": provider_id, "broker_label": str(quote.get("broker_label") or ""),
        "source_name": source_name, "quote_id": str(quote.get("quote_id") or ""),
    }


def submit_paper_order(
    *, mode: str, symbol: str, side: str, quantity_units: float,
    idempotency_key: str, decision_time: str, strategy_id: str | None = None,
    decision_id: str | None = None, commission_bps_per_side: float = 2.0,
    slippage_bps_per_side: float = 0.5, stop_loss_price: float | None = None,
    take_profit_price: float | None = None, purpose: str = "ENTRY",
    position_id: str | None = None, source_name: str | None = None,
    portfolio_key: str = "default",
) -> dict:
    _ensure_schema()
    mode = str(mode).upper()
    symbol = str(symbol).upper().replace("/", "").strip()
    side = str(side).upper()
    purpose = str(purpose).upper()
    portfolio_key = str(portfolio_key).strip() or "default"
    if mode not in {"LIVE_PAPER", "HISTORICAL_PAPER"}:
        raise ValueError("Only LIVE_PAPER and HISTORICAL_PAPER are supported; LIVE_REAL is locked.")
    if not config.PAPER_TRADING_ENABLED:
        raise ValueError("Paper trading is disabled in local configuration.")
    if not get_instrument(symbol):
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    if side not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")
    if purpose not in {"ENTRY", "EXIT"}:
        raise ValueError("purpose must be ENTRY or EXIT")
    if not 8 <= len(str(idempotency_key or "")) <= 128:
        raise ValueError("idempotency_key must contain 8 to 128 characters")
    if len(portfolio_key) > 128:
        raise ValueError("portfolio_key must be no longer than 128 characters")
    quantity = _number(quantity_units, "quantity_units", 1e-8, 1_000_000_000)
    commission = _number(commission_bps_per_side, "commission_bps_per_side", 0, 1000)
    slippage = _number(slippage_bps_per_side, "slippage_bps_per_side", 0, 1000)
    cutoff = _utc(decision_time, "decision_time")
    stop = _number(stop_loss_price, "stop_loss_price", 1e-12, 1e12) if stop_loss_price is not None else None
    target = _number(take_profit_price, "take_profit_price", 1e-12, 1e12) if take_profit_price is not None else None
    if purpose == "EXIT" and not position_id:
        raise ValueError("EXIT orders require position_id")

    request = {
        "mode": mode, "purpose": purpose, "position_id": position_id, "decision_id": decision_id,
        "strategy_id": strategy_id, "portfolio_key": portfolio_key, "symbol": symbol, "side": side,
        "quantity_units": quantity, "decision_time": _iso(cutoff), "commission_bps_per_side": commission,
        "slippage_bps_per_side": slippage, "stop_loss_price": stop, "take_profit_price": target,
        "source_name": source_name,
    }
    request_hash = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    # Check idempotency before touching the market-data adapter. This lets a
    # retry replay its persisted result even after a source disconnects.
    with db_session() as preflight_conn:
        previous = preflight_conn.execute(
            "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if previous:
            if previous["request_sha256"] != request_hash:
                raise ValueError("Idempotency key was already used with different order parameters.")
            return {"order": dict(previous), "replayed": True, "simulated_only": True,
                    "live_trading_enabled": False}

    # Resolve the terminal/source lock before acquiring the SQLite write lock.
    preferred_source = _live_source() if mode == "LIVE_PAPER" else None

    with db_session() as conn:
        # Serialize idempotency, exposure checks, reservation and order insertion.
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute(
            "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if previous:
            if previous["request_sha256"] != request_hash:
                raise ValueError("Idempotency key was already used with different order parameters.")
            return {"order": dict(previous), "replayed": True, "simulated_only": True,
                    "live_trading_enabled": False}

        status = "ACCEPTED"
        rejection = None
        provider_id = broker_label = None

        if mode == "LIVE_PAPER":
            if preferred_source is None:
                status, rejection = "REJECTED", "The MT5 live market-data adapter is disconnected."
            else:
                try:
                    live_quote = _live_quote(conn, symbol, preferred_source)
                    provider_id, broker_label = live_quote["provider_id"], live_quote["broker_label"]
                    if purpose == "ENTRY":
                        active = conn.execute(
                            """SELECT COUNT(*) AS n FROM paper_engine_positions
                               WHERE mode=? AND portfolio_key=? AND symbol=? AND status!='CLOSED'""",
                            (mode, portfolio_key, symbol),
                        ).fetchone()["n"]
                        pending = conn.execute(
                            """SELECT COUNT(*) AS n FROM paper_engine_orders
                               WHERE mode=? AND portfolio_key=? AND symbol=? AND purpose='ENTRY'
                               AND status IN ('SUBMITTED','ACCEPTED','PARTIALLY_FILLED')""",
                            (mode, portfolio_key, symbol),
                        ).fetchone()["n"]
                        if int(active or 0) + int(pending or 0):
                            raise ValueError("An open or pending paper entry already exists for this symbol and portfolio.")
                        from .portfolio_risk import evaluate_paper_entry
                        risk = evaluate_paper_entry(symbol=symbol, side=side, quantity_units=quantity, conn=conn)
                        if not risk["approved"]:
                            raise ValueError("Portfolio risk governor rejected entry: " + "; ".join(risk["reasons"]))
                    else:
                        position = conn.execute(
                            "SELECT * FROM paper_engine_positions WHERE position_id=? AND mode=? AND portfolio_key=?",
                            (position_id,mode,portfolio_key),
                        ).fetchone()
                        if (not position or position["status"] == "CLOSED" or
                                position["symbol"] != symbol or position["side"] == side):
                            raise ValueError("Live-Paper EXIT must reference an open position with matching symbol and opposite side.")
                        if (position["provider_id"] != provider_id or position["broker_label"] != broker_label):
                            raise ValueError("Live-Paper EXIT requires the original provider and broker source.")
                except (ValueError, RuntimeError) as exc:
                    status, rejection = "REJECTED", str(exc)[:1000]
        elif purpose == "EXIT":
            position = conn.execute(
                "SELECT * FROM paper_engine_positions WHERE position_id=? AND mode=? AND portfolio_key=?",
                (position_id, mode, portfolio_key),
            ).fetchone()
            if not position or position["status"] == "CLOSED":
                raise ValueError("Historical-Paper position is missing or already closed.")
            if position["symbol"] != symbol or position["side"] == side:
                raise ValueError("EXIT order must match the position symbol and use the opposite side.")
            if source_name and position["source_name"] != source_name:
                raise ValueError("EXIT source must match the position's recorded source.")
            provider_id, broker_label = position["provider_id"], position["broker_label"]

        if status == "ACCEPTED" and purpose == "EXIT":
            reserved_row = conn.execute(
                """SELECT COALESCE(SUM(requested_quantity-filled_quantity),0) AS quantity
                   FROM paper_engine_orders
                   WHERE position_id=? AND mode=? AND purpose='EXIT'
                     AND status IN ('SUBMITTED','ACCEPTED','PARTIALLY_FILLED')""",
                (position_id, mode),
            ).fetchone()
            reserved = max(0.0, float(reserved_row["quantity"] or 0))
            open_row = conn.execute(
                "SELECT open_quantity_units FROM paper_engine_positions WHERE position_id=? AND mode=?",
                (position_id, mode),
            ).fetchone()
            available = max(0.0, float(open_row["open_quantity_units"] or 0) - reserved) if open_row else 0.0
            if quantity > available + 1e-9:
                reason = (f"Exit quantity exceeds unreserved open quantity ({available:g} available; "
                          f"{reserved:g} already reserved).")
                if mode == "LIVE_PAPER":
                    status, rejection = "REJECTED", reason
                else:
                    raise ValueError(reason)

        order_id = str(uuid4())
        now = utc_now()
        payload = {
            "paper_engine_version": PAPER_ENGINE_VERSION, "mode": mode, "purpose": purpose,
            "decision_id": decision_id, "strategy_id": strategy_id, "portfolio_key": portfolio_key,
            "source_name": source_name or provider_id,
            "risk_review": "LIVE_PORTFOLIO_GOVERNOR" if mode == "LIVE_PAPER" else "HISTORICAL_RESEARCH_SIMULATION",
            "real_execution": False,
        }
        conn.execute(
            """INSERT INTO paper_engine_orders
               (order_id,idempotency_key,request_sha256,mode,purpose,position_id,decision_id,strategy_id,
                portfolio_key,symbol,side,requested_quantity,filled_quantity,average_fill_price,status,
                rejection_reason,decision_time,created_at,updated_at,provider_id,broker_label,source_name,
                commission_bps_per_side,slippage_bps_per_side,stop_loss_price,take_profit_price,payload_json)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (order_id,idempotency_key,request_hash,mode,purpose,position_id,decision_id,strategy_id,
             portfolio_key,symbol,side,quantity,0,None,status,rejection,_iso(cutoff),now,now,
             provider_id,broker_label,source_name or provider_id,commission,slippage,stop,target,
             json.dumps(payload,sort_keys=True)),
        )
        _event(conn,order_id=order_id,position_id=position_id,mode=mode,event_type="SUBMITTED",
               event_time=_iso(cutoff),payload={"side":side,"quantity":quantity,"purpose":purpose})
        if status != "SUBMITTED":
            _event(conn,order_id=order_id,position_id=position_id,mode=mode,event_type=status,
                   event_time=_iso(cutoff),payload={"reason":rejection,"side":side,"quantity":quantity})
        order = dict(conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone())
    return {"order":order,"replayed":False,"simulated_only":True,
            "live_trading_enabled":False,"rejection_reason":rejection}


def _fill_request_fingerprint(order: dict, quantity_units: float, quote: dict | None):
    quantity = _number(quantity_units, "quantity_units", 1e-8, 1_000_000_000)
    request = {"order_id": str(order["order_id"]), "mode": str(order["mode"]),
               "quantity_units": quantity}
    normalized_quote = None
    if order["mode"] == "HISTORICAL_PAPER":
        normalized_quote = _historical_quote(quote, order=order)
        request["quote"] = normalized_quote
    elif quote is not None:
        raise ValueError("Live-Paper quotes are read from the connected market-data adapter, not caller input.")
    digest = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return quantity, digest, normalized_quote


def _fill_replay_result(conn, prior_fill, request_sha256: str, quantity: float,
                        normalized_quote: dict | None) -> dict:
    fill = dict(prior_fill)
    if fill["order_id"] == "":
        raise ValueError("Fill idempotency key does not identify a valid order.")
    try:
        payload = json.loads(fill["payload_json"] or "{}")
    except (TypeError, ValueError):
        payload = {}
    stored_hash = payload.get("request_sha256")
    if stored_hash:
        if stored_hash != request_sha256:
            raise ValueError("Fill idempotency key was already used with different request parameters.")
    else:
        # Backward-compatible verification for fills written before Build 5.8.
        if abs(float(fill["quantity_units"]) - quantity) > 1e-9:
            raise ValueError("Fill idempotency key was already used with different request parameters.")
        if normalized_quote is not None:
            legacy_pairs = {
                "bid": (float(fill["reference_bid"]), float(normalized_quote["bid"])),
                "ask": (float(fill["reference_ask"]), float(normalized_quote["ask"])),
            }
            if any(abs(left-right) > 1e-12 for left, right in legacy_pairs.values()):
                raise ValueError("Fill idempotency key was already used with a different historical quote.")
            for old_key, new_key in (("quote_event_time", "event_time"),
                                     ("quote_available_at", "available_at"),
                                     ("provider_id", "provider_id"),
                                     ("broker_label", "broker_label"),
                                     ("source_name", "source_name"),
                                     ("quote_id", "quote_id")):
                if str(payload.get(old_key) or "") != str(normalized_quote.get(new_key) or ""):
                    raise ValueError("Fill idempotency key was already used with a different historical quote.")

    order_row = conn.execute(
        "SELECT * FROM paper_engine_orders WHERE order_id=?", (fill["order_id"],)
    ).fetchone()
    position_row = conn.execute(
        "SELECT * FROM paper_engine_positions WHERE position_id=?", (fill["position_id"],)
    ).fetchone()
    return {
        "order": dict(order_row) if order_row else None,
        "fill": fill,
        "position": dict(position_row) if position_row else None,
        "replayed": True,
        "simulated_only": True,
        "live_trading_enabled": False,
    }


def fill_paper_order(
    *, order_id: str, quantity_units: float, idempotency_key: str,
    quote: dict | None = None,
) -> dict:
    _ensure_schema()
    if not 8 <= len(str(idempotency_key or "")) <= 128:
        raise ValueError("idempotency_key must contain 8 to 128 characters")
    # Resolve live source before taking the transaction lock.
    with db_session() as read_conn:
        current = read_conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()
        if not current:
            raise ValueError("Paper order not found.")
        current_order = dict(current)
        mode, symbol = current_order["mode"], current_order["symbol"]
        expected_provider, expected_broker = current_order["provider_id"], current_order["broker_label"]
        normalized_quantity, request_sha256, normalized_quote = _fill_request_fingerprint(
            current_order, quantity_units, quote
        )
        prior = read_conn.execute(
            "SELECT * FROM paper_engine_fills WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if prior:
            if prior["order_id"] != order_id:
                raise ValueError("Fill idempotency key was already used for another order.")
            return _fill_replay_result(
                read_conn, prior, request_sha256, normalized_quantity, normalized_quote
            )
    source = _live_source() if mode == "LIVE_PAPER" else None
    if mode == "LIVE_PAPER" and current["purpose"] == "EXIT":
        from .paper_circuit_breakers import ensure_circuit_schema
        ensure_circuit_schema()

    with db_session() as conn:
        # Prevent competing fills/cancellation from reading the same remaining quantity.
        conn.execute("BEGIN IMMEDIATE")
        prior_fill = conn.execute(
            "SELECT * FROM paper_engine_fills WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if prior_fill:
            if prior_fill["order_id"] != order_id:
                raise ValueError("Fill idempotency key was already used for another order.")
            return _fill_replay_result(
                conn, prior_fill, request_sha256, normalized_quantity, normalized_quote
            )
        raw = conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()
        if not raw:
            raise ValueError("Paper order not found.")
        order = dict(raw)
        if order["status"] not in {"ACCEPTED","PARTIALLY_FILLED"}:
            raise ValueError(f"Order cannot be filled from status {order['status']}.")
        remaining = float(order["requested_quantity"])-float(order["filled_quantity"])
        quantity = _number(quantity_units,"quantity_units",1e-8,remaining)

        if order["mode"] == "LIVE_PAPER":
            if quote is not None:
                raise ValueError("Live-Paper quotes are read from the connected market-data adapter, not caller input.")
            if source is None:
                raise ValueError("The MT5 adapter disconnected before the simulated fill.")
            if source[0] != expected_provider or source[1] != expected_broker:
                raise ValueError("The active provider/broker changed after order acceptance.")
            live_quote = _live_quote(conn,symbol,source)
        else:
            live_quote = _historical_quote(quote,order=order)

        quote_time = _utc(live_quote["event_time"],"quote.event_time")
        available_time = _utc(live_quote["available_at"],"quote.available_at")
        decision_time = _utc(order["decision_time"],"order.decision_time")
        if order["mode"] == "HISTORICAL_PAPER":
            if quote_time < decision_time or available_time < decision_time:
                raise ValueError("Future-data leakage blocked: the fill quote was not available after the strategy decision.")
        prior = conn.execute(
            "SELECT event_time FROM paper_engine_fills WHERE order_id=? ORDER BY event_time DESC LIMIT 1",
            (order_id,),
        ).fetchone()
        if prior and quote_time < _utc(prior["event_time"],"prior_fill.event_time"):
            raise ValueError("Fill quote timestamps must be monotonic.")

        reference = live_quote["ask"] if order["side"] == "LONG" else live_quote["bid"]
        slip_rate = float(order["slippage_bps_per_side"])/10000.0
        fill_price = reference*(1+slip_rate if order["side"]=="LONG" else 1-slip_rate)
        commission = quantity*fill_price*float(order["commission_bps_per_side"])/10000.0
        fill_id = str(uuid4())
        position_id = order["position_id"]

        if order["purpose"] == "ENTRY":
            if position_id:
                prior_exit = conn.execute(
                    "SELECT fill_id FROM paper_engine_fills WHERE position_id=? AND fill_type='EXIT' LIMIT 1",
                    (position_id,),
                ).fetchone()
                if prior_exit:
                    raise ValueError(
                        "A partially filled entry cannot receive additional fills after its position has been reduced; cancel the remaining entry quantity first."
                    )
                position = conn.execute(
                    "SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)
                ).fetchone()
                if not position or position["status"] == "CLOSED" or position["side"] != order["side"]:
                    raise ValueError("The partially filled entry's paper position is not open.")
                old_open = float(position["open_quantity_units"])
                total_open = old_open+quantity
                average = (float(position["average_entry_price"])*old_open+fill_price*quantity)/total_open
                conn.execute(
                    """UPDATE paper_engine_positions SET quantity_units=quantity_units+?,
                       open_quantity_units=?,average_entry_price=?,entry_commission=entry_commission+?
                       WHERE position_id=?""",
                    (quantity,total_open,average,commission,position_id),
                )
            else:
                active = conn.execute(
                    """SELECT position_id FROM paper_engine_positions
                       WHERE mode=? AND portfolio_key=? AND symbol=? AND status!='CLOSED'""",
                    (order["mode"],order["portfolio_key"],order["symbol"]),
                ).fetchone()
                if active:
                    raise ValueError("An open paper position already exists for this symbol and portfolio.")
                position_id = str(uuid4())
                conn.execute(
                    """INSERT INTO paper_engine_positions
                       (position_id,mode,order_id,strategy_id,portfolio_key,symbol,side,quantity_units,
                        open_quantity_units,average_entry_price,entry_commission,exit_commission,
                        realized_gross_pnl,stop_loss_price,take_profit_price,status,provider_id,
                        broker_label,source_name,opened_at,closed_at,payload_json)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (position_id,order["mode"],order_id,order["strategy_id"],order["portfolio_key"],
                     order["symbol"],order["side"],quantity,quantity,fill_price,commission,0,0,
                     order["stop_loss_price"],order["take_profit_price"],"OPEN",
                     live_quote["provider_id"],live_quote["broker_label"],live_quote["source_name"],
                     _iso(quote_time),None,json.dumps({"decision_id":order["decision_id"]})),
                )
        else:
            position = conn.execute(
                "SELECT * FROM paper_engine_positions WHERE position_id=? AND mode=? AND portfolio_key=?",
                (order["position_id"],order["mode"],order["portfolio_key"]),
            ).fetchone()
            if not position or position["status"] == "CLOSED":
                raise ValueError("EXIT position is missing or closed.")
            if order["side"] == position["side"] or order["symbol"] != position["symbol"]:
                raise ValueError("EXIT side/symbol does not match the open position.")
            open_quantity = float(position["open_quantity_units"])
            if quantity > open_quantity+1e-9:
                raise ValueError("Exit quantity cannot exceed the remaining open position.")
            entry = float(position["average_entry_price"])
            gross = (fill_price-entry)*quantity if position["side"]=="LONG" else (entry-fill_price)*quantity
            left = max(0.0,open_quantity-quantity)
            conn.execute(
                """UPDATE paper_engine_positions SET open_quantity_units=?,exit_commission=exit_commission+?,
                   realized_gross_pnl=realized_gross_pnl+?,status=?,closed_at=?
                   WHERE position_id=?""",
                (left,commission,gross,"CLOSED" if left<=1e-9 else "PARTIALLY_CLOSED",
                 _iso(quote_time) if left<=1e-9 else None,order["position_id"]),
            )
            position_id = order["position_id"]

        new_filled = float(order["filled_quantity"])+quantity
        new_status = "FILLED" if new_filled >= float(order["requested_quantity"])-1e-9 else "PARTIALLY_FILLED"
        old_average = float(order["average_fill_price"] or 0)
        average_fill = (old_average*float(order["filled_quantity"])+fill_price*quantity)/new_filled
        payload = {
            "mode":order["mode"],"purpose":order["purpose"],"order_id":order_id,
            "position_id":position_id,"symbol":order["symbol"],"side":order["side"],
            "quantity_units":quantity,"reference_bid":live_quote["bid"],"reference_ask":live_quote["ask"],
            "fill_price":fill_price,"commission":commission,"quote_event_time":live_quote["event_time"],
            "quote_available_at":live_quote["available_at"],"provider_id":live_quote["provider_id"],
            "broker_label":live_quote["broker_label"],"source_name":live_quote["source_name"],
            "quote_id":live_quote["quote_id"],"quote_age_seconds":live_quote.get("quote_age_seconds"),
            "request_sha256":request_sha256,
        }
        conn.execute(
            """INSERT INTO paper_engine_fills
               (fill_id,idempotency_key,order_id,position_id,fill_type,mode,event_time,recorded_at,
                symbol,side,quantity_units,reference_bid,reference_ask,fill_price,commission,
                provider_id,broker_label,source_name,quote_id,slippage_bps_per_side,
                commission_bps_per_side,payload_json)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (fill_id,idempotency_key,order_id,position_id,order["purpose"],order["mode"],
             _iso(quote_time),utc_now(),order["symbol"],order["side"],quantity,live_quote["bid"],
             live_quote["ask"],fill_price,commission,live_quote["provider_id"],
             live_quote["broker_label"],live_quote["source_name"],live_quote["quote_id"],
             order["slippage_bps_per_side"],order["commission_bps_per_side"],json.dumps(payload,sort_keys=True)),
        )
        if order["purpose"] == "EXIT" and order["mode"] == "LIVE_PAPER":
            from .paper_circuit_breakers import record_unified_realized_fill
            from .live_paper import _quote as read_live_quote
            original_quantity = float(position["quantity_units"])
            if original_quantity <= 0:
                raise ValueError("Cannot allocate entry commission from a non-positive original quantity.")
            allocated_entry_commission = float(position["entry_commission"]) * quantity / original_quantity
            net_realized_quote = float(gross) - float(commission) - allocated_entry_commission
            risk_close_quote = {**live_quote, "tick_id": live_quote.get("quote_id")}
            record_unified_realized_fill(
                conn=conn,
                fill_id=fill_id,
                position=dict(position),
                net_pnl_quote=net_realized_quote,
                close_quote=risk_close_quote,
                quote_reader=lambda db_conn, conversion_symbol, provider_id, broker_label: read_live_quote(
                    db_conn, conversion_symbol, provider_id, broker_label
                ),
            )

        conn.execute(
            """UPDATE paper_engine_orders SET filled_quantity=?,average_fill_price=?,status=?,
               updated_at=?,position_id=COALESCE(position_id,?) WHERE order_id=?""",
            (new_filled,average_fill,new_status,utc_now(),position_id,order_id),
        )
        _event(conn,order_id=order_id,position_id=position_id,mode=order["mode"],
               event_type=new_status,event_time=_iso(quote_time),
               payload={"fill_id":fill_id,"filled_quantity":quantity,
                        "cumulative_quantity":new_filled,"average_fill_price":average_fill})
        if order["purpose"] == "EXIT":
            current_position = conn.execute(
                "SELECT status,open_quantity_units FROM paper_engine_positions WHERE position_id=?",
                (position_id,),
            ).fetchone()
            _event(conn,order_id=order_id,position_id=position_id,mode=order["mode"],
                   event_type=current_position["status"],event_time=_iso(quote_time),
                   payload={"remaining_quantity":current_position["open_quantity_units"]})
        fill = dict(conn.execute("SELECT * FROM paper_engine_fills WHERE fill_id=?",(fill_id,)).fetchone())
        updated_order = dict(conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone())
        pos = conn.execute("SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)).fetchone()
        position_result = dict(pos) if pos else None
    return {"order":updated_order,"fill":fill,"position":position_result,
            "replayed":False,"simulated_only":True,"live_trading_enabled":False}


def cancel_paper_order(*, order_id: str, reason: str = "USER_CANCELLED") -> dict:
    _ensure_schema()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()
        if not row:
            raise ValueError("Paper order not found.")
        if row["status"] == "CANCELLED":
            return {"order":dict(row),"replayed":True,"simulated_only":True,"live_trading_enabled":False}
        if row["status"] not in {"SUBMITTED","ACCEPTED","PARTIALLY_FILLED"}:
            raise ValueError(f"Order cannot be cancelled from status {row['status']}.")
        now=utc_now()
        conn.execute("UPDATE paper_engine_orders SET status='CANCELLED',updated_at=? WHERE order_id=?",
                     (now,order_id))
        _event(conn,order_id=order_id,position_id=row["position_id"],mode=row["mode"],
               event_type="CANCELLED",event_time=now,
               payload={"reason":str(reason)[:500],"filled_quantity":row["filled_quantity"],
                        "unfilled_quantity":max(0,float(row["requested_quantity"])-float(row["filled_quantity"]))})
        return {"order":dict(conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()),
                "replayed":False,"simulated_only":True,"live_trading_enabled":False}


def protect_paper_position(*, position_id: str, stop_loss_price: float | None,
                           take_profit_price: float | None) -> dict:
    _ensure_schema()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)).fetchone()
        if not row or row["status"]=="CLOSED":
            raise ValueError("Open paper position not found.")
        stop=_number(stop_loss_price,"stop_loss_price",1e-12,1e12) if stop_loss_price is not None else None
        target=_number(take_profit_price,"take_profit_price",1e-12,1e12) if take_profit_price is not None else None
        if stop is None and target is None:
            raise ValueError("At least one protective stop-loss or take-profit price is required.")
        entry=float(row["average_entry_price"])
        if row["side"]=="LONG":
            if stop is not None and stop>=entry: raise ValueError("LONG stop loss must be below average entry.")
            if target is not None and target<=entry: raise ValueError("LONG take profit must be above average entry.")
        else:
            if stop is not None and stop<=entry: raise ValueError("SHORT stop loss must be above average entry.")
            if target is not None and target>=entry: raise ValueError("SHORT take profit must be below average entry.")
        now=utc_now()
        conn.execute("UPDATE paper_engine_positions SET stop_loss_price=?,take_profit_price=?,status='PROTECTED' WHERE position_id=?",
                     (stop,target,position_id))
        _event(conn,order_id=row["order_id"],position_id=position_id,mode=row["mode"],
               event_type="PROTECTED",event_time=now,
               payload={"stop_loss_price":stop,"take_profit_price":target})
        return {"position":dict(conn.execute("SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)).fetchone()),
                "simulated_only":True,"live_trading_enabled":False}


def _derived_close_keys(idempotency_key: str) -> tuple[str, str]:
    raw = str(idempotency_key or "")
    if not 8 <= len(raw) <= 128:
        raise ValueError("idempotency_key must contain 8 to 128 characters")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"close:{digest}:order", f"close:{digest}:fill"


def close_paper_position(*, position_id: str, quantity_units: float | None = None,
                         idempotency_key: str, quote: dict | None = None,
                         slippage_bps_per_side: float = 0.5,
                         commission_bps_per_side: float = 2.0,
                         decision_time: str | None = None) -> dict:
    _ensure_schema()
    order_key, fill_key = _derived_close_keys(idempotency_key)
    # Retain compatibility with close commands written by 5.7 and earlier,
    # whose derived keys used a truncated caller token.
    legacy_order_key = str(idempotency_key)[:110] + ":order"
    legacy_fill_key = str(idempotency_key)[:110] + ":fill"
    active_fill_key = fill_key
    with db_session() as conn:
        existing_row = conn.execute(
            "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (order_key,)
        ).fetchone()
        if not existing_row and legacy_order_key != order_key:
            legacy_row = conn.execute(
                "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (legacy_order_key,)
            ).fetchone()
            # A pre-5.8 truncated key may belong to a different request that
            # shared its first 110 characters. Only adopt it for the same position.
            if legacy_row and legacy_row["position_id"] == position_id and legacy_row["purpose"] == "EXIT":
                existing_row = legacy_row
                order_key = legacy_order_key
                active_fill_key = legacy_fill_key
        existing_fill = conn.execute(
            "SELECT * FROM paper_engine_fills WHERE idempotency_key=?", (active_fill_key,)
        ).fetchone()
        position_row = conn.execute(
            "SELECT * FROM paper_engine_positions WHERE position_id=?", (position_id,)
        ).fetchone()

    if existing_row:
        existing_order = dict(existing_row)
        if existing_order["position_id"] != position_id or existing_order["purpose"] != "EXIT":
            raise ValueError("Close idempotency key belongs to a different position or order purpose.")
        requested = float(existing_order["requested_quantity"])
        if quantity_units is not None:
            supplied = _number(quantity_units, "quantity_units", 1e-8, 1_000_000_000)
            if abs(supplied-requested) > 1e-9:
                raise ValueError("Close idempotency key was already used with a different quantity.")
        commission = _number(commission_bps_per_side, "commission_bps_per_side", 0, 1000)
        slippage = _number(slippage_bps_per_side, "slippage_bps_per_side", 0, 1000)
        if abs(float(existing_order["commission_bps_per_side"])-commission) > 1e-12:
            raise ValueError("Close idempotency key was already used with different commission assumptions.")
        if abs(float(existing_order["slippage_bps_per_side"])-slippage) > 1e-12:
            raise ValueError("Close idempotency key was already used with different slippage assumptions.")
        if decision_time is not None and _iso(_utc(decision_time, "decision_time")) != existing_order["decision_time"]:
            raise ValueError("Close idempotency key was already used with a different decision time.")
        if existing_fill:
            replay_quantity = float(existing_fill["quantity_units"])
            return fill_paper_order(
                order_id=existing_order["order_id"], quantity_units=replay_quantity,
                idempotency_key=active_fill_key, quote=quote,
            )
        if existing_order["status"] not in {"ACCEPTED", "PARTIALLY_FILLED"}:
            raise ValueError(f"Close order cannot be resumed from status {existing_order['status']}.")
        remaining = requested-float(existing_order["filled_quantity"])
        if remaining <= 1e-9:
            raise ValueError("Close order has no remaining quantity to fill.")
        return fill_paper_order(
            order_id=existing_order["order_id"], quantity_units=remaining,
            idempotency_key=active_fill_key, quote=quote,
        )

    if not position_row or position_row["status"] == "CLOSED":
        raise ValueError("Open paper position not found.")
    pos = dict(position_row)
    quantity = float(pos["open_quantity_units"]) if quantity_units is None else _number(
        quantity_units, "quantity_units", 1e-8, float(pos["open_quantity_units"])
    )
    side = "SHORT" if pos["side"] == "LONG" else "LONG"
    order = submit_paper_order(
        mode=pos["mode"], symbol=pos["symbol"], side=side, quantity_units=quantity,
        idempotency_key=order_key,
        decision_time=decision_time or (quote or {}).get("event_time") or utc_now(),
        strategy_id=pos["strategy_id"], purpose="EXIT", position_id=position_id,
        commission_bps_per_side=commission_bps_per_side,
        slippage_bps_per_side=slippage_bps_per_side,
        source_name=pos["source_name"], portfolio_key=pos["portfolio_key"],
    )
    if order["order"]["status"] == "REJECTED":
        raise ValueError(order.get("rejection_reason") or "Close order rejected.")
    return fill_paper_order(
        order_id=order["order"]["order_id"], quantity_units=quantity,
        idempotency_key=fill_key, quote=quote,
    )


def paper_engine_state(limit: int = 100) -> dict:
    _ensure_schema()
    bounded=max(1,min(int(limit),500))
    with db_session() as conn:
        orders=conn.execute("SELECT * FROM paper_engine_orders ORDER BY created_at DESC LIMIT ?",(bounded,)).fetchall()
        positions=conn.execute("SELECT * FROM paper_engine_positions ORDER BY opened_at DESC LIMIT ?",(bounded,)).fetchall()
        fills=conn.execute("SELECT * FROM paper_engine_fills ORDER BY recorded_at DESC LIMIT ?",(bounded,)).fetchall()
        events=conn.execute("SELECT * FROM paper_engine_events ORDER BY recorded_at DESC LIMIT ?",(bounded,)).fetchall()
    return {
        "orders":[dict(x) for x in orders],"positions":[dict(x) for x in positions],
        "fills":[dict(x) for x in fills],"events":[dict(x) for x in events],
        "paper_engine_version":PAPER_ENGINE_VERSION,"simulated_only":True,"live_trading_enabled":False,
    }
