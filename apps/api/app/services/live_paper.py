"""Explicit-parameter live-quote paper fills. This module has no broker order route."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from ..core import config
from ..core.database import db_session
from .portfolio_risk import evaluate_paper_entry

PAPER_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_paper_orders (
    order_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
    request_sha256 TEXT NOT NULL, created_at TEXT NOT NULL, symbol TEXT NOT NULL,
    provider_id TEXT NOT NULL, broker_label TEXT NOT NULL,
    side TEXT NOT NULL, quantity_units REAL NOT NULL, slippage_bps REAL NOT NULL,
    commission_bps_per_side REAL NOT NULL, quote_tick_id TEXT NOT NULL,
    quote_event_time TEXT NOT NULL, quote_age_seconds REAL NOT NULL,
    reference_bid REAL NOT NULL, reference_ask REAL NOT NULL,
    fill_price REAL NOT NULL, entry_commission REAL NOT NULL,
    status TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_live_paper_orders_created ON live_paper_orders(created_at DESC);
CREATE TABLE IF NOT EXISTS live_paper_positions (
    position_id TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE,
    opened_at TEXT NOT NULL, closed_at TEXT, symbol TEXT NOT NULL,
    provider_id TEXT NOT NULL, broker_label TEXT NOT NULL,
    side TEXT NOT NULL, quantity_units REAL NOT NULL, entry_price REAL NOT NULL,
    entry_commission REAL NOT NULL, exit_price REAL, exit_commission REAL,
    gross_pnl REAL, net_pnl REAL, status TEXT NOT NULL,
    close_quote_tick_id TEXT, close_quote_event_time TEXT,
    FOREIGN KEY(order_id) REFERENCES live_paper_orders(order_id)
);
CREATE INDEX IF NOT EXISTS idx_live_paper_positions_status ON live_paper_positions(status,opened_at DESC);
CREATE TABLE IF NOT EXISTS live_paper_fills (
    fill_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
    position_id TEXT NOT NULL, order_id TEXT NOT NULL, fill_type TEXT NOT NULL,
    created_at TEXT NOT NULL, symbol TEXT NOT NULL, provider_id TEXT NOT NULL,
    broker_label TEXT NOT NULL, side TEXT NOT NULL,
    quantity_units REAL NOT NULL, fill_price REAL NOT NULL,
    quote_tick_id TEXT NOT NULL, quote_event_time TEXT NOT NULL,
    quote_age_seconds REAL NOT NULL, slippage_bps REAL NOT NULL,
    commission_bps_per_side REAL NOT NULL, commission REAL NOT NULL,
    gross_pnl REAL, net_pnl REAL, payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_paper_fills_position ON live_paper_fills(position_id,created_at);
CREATE TRIGGER IF NOT EXISTS live_paper_fills_no_update BEFORE UPDATE ON live_paper_fills
    BEGIN SELECT RAISE(ABORT, 'live_paper_fills are append-only'); END;
CREATE TRIGGER IF NOT EXISTS live_paper_fills_no_delete BEFORE DELETE ON live_paper_fills
    BEGIN SELECT RAISE(ABORT, 'live_paper_fills are append-only'); END;
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None = None) -> str:
    return (value or _now()).isoformat()


def _ensure_schema() -> None:
    with db_session() as conn:
        conn.executescript(PAPER_SCHEMA)


def _current_source() -> tuple[str, str] | None:
    """Read the active MT5 source before opening a database transaction.

    This keeps lock ordering consistent with the recorder, which takes the
    terminal lock before querying SQLite, and avoids a DB-lock/terminal-lock
    inversion during concurrent paper entries.
    """
    from .live_market_data import live_market_service
    with live_market_service._lock:
        provider = live_market_service._provider
        if provider is None or not live_market_service._connected_at:
            return None
        return str(provider.provider_id), live_market_service._broker_label or "Unknown broker"


def _quote(conn, symbol: str, provider_id: str | None = None,
           broker_label: str | None = None) -> dict:
    if symbol not in config.MT5_SYMBOL_MAP:
        raise ValueError(f"Unsupported active Forex pair: {symbol}")
    if provider_id is None or broker_label is None:
        source = conn.execute(
            """SELECT provider_id,broker_label FROM live_ticks
               ORDER BY observed_at DESC,rowid DESC LIMIT 1"""
        ).fetchone()
        if source is None:
            raise ValueError(f"No live tick is recorded for {symbol}. Start the recorder and wait for a valid tick.")
        provider_id, broker_label = source["provider_id"], source["broker_label"]
    row = conn.execute(
        """SELECT tick_id,event_time,event_ts_ms,bid,ask,quality_status,provider_id,broker_label
           FROM live_ticks WHERE symbol=? AND provider_id=? AND broker_label=?
           ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 1""",
        (symbol, provider_id, broker_label),
    ).fetchone()
    if row is None:
        raise ValueError(f"No live tick is recorded for {symbol} from {broker_label}.")
    if row["quality_status"] != "VALID" or row["bid"] is None or row["ask"] is None:
        raise ValueError(f"Latest {symbol} tick is not a valid two-sided quote.")
    age = (_now().timestamp() * 1000 - int(row["event_ts_ms"])) / 1000
    if age < -5:
        raise ValueError(f"Latest {symbol} tick is future-dated after configured timestamp normalization.")
    if age > max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS)):
        raise ValueError(f"Latest {symbol} tick is stale ({age:.1f}s old); paper fill rejected.")
    bid, ask = float(row["bid"]), float(row["ask"])
    if bid <= 0 or ask < bid:
        raise ValueError(f"Latest {symbol} quote failed price validation.")
    return {
        "tick_id": row["tick_id"], "event_time": row["event_time"],
        "age_seconds": round(age, 3), "bid": bid, "ask": ask,
        "provider_id": row["provider_id"], "broker_label": row["broker_label"],
    }


def create_live_paper_order(
    *, symbol: str, side: str, quantity_units: float, slippage_bps: float,
    commission_bps_per_side: float, idempotency_key: str,
) -> dict:
    _ensure_schema()
    if not config.PAPER_TRADING_ENABLED:
        raise ValueError("Paper trading is disabled in configuration.")
    symbol = symbol.upper().replace("/", "").strip()
    side = side.upper().strip()
    if side not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")
    quantity = float(quantity_units)
    slip = float(slippage_bps)
    commission_rate = float(commission_bps_per_side)
    if not (0 < quantity <= 1_000_000_000):
        raise ValueError("quantity_units must be greater than 0 and no more than 1,000,000,000 base units")
    if not (0 <= slip <= 1000 and 0 <= commission_rate <= 1000):
        raise ValueError("slippage_bps and commission_bps_per_side must each be between 0 and 1000")
    if not idempotency_key or not 8 <= len(idempotency_key) <= 128:
        raise ValueError("idempotency_key must contain 8 to 128 characters")
    request = {
        "symbol": symbol, "side": side, "quantity_units": quantity,
        "slippage_bps": slip, "commission_bps_per_side": commission_rate,
    }
    request_hash = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    # Resolve the currently connected source before taking the SQLite lock.
    preferred_source = _current_source()

    with db_session() as conn:
        previous = conn.execute(
            "SELECT * FROM live_paper_orders WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if previous:
            if previous["request_sha256"] != request_hash:
                raise ValueError("Idempotency key was already used with different order parameters.")
            position = conn.execute(
                "SELECT * FROM live_paper_positions WHERE order_id=?", (previous["order_id"],)
            ).fetchone()
            return {"order": dict(previous), "position": dict(position), "replayed": True, "simulated": True}
        if preferred_source is None:
            raise ValueError("The MT5 live market-data adapter is disconnected. Connect MT5 before creating a live paper fill.")

        # Nexora 2.4.1 hotfix: connection and quote validation precede portfolio risk.
        # A disconnected adapter or stale quote is rejected before risk preflight.
        quote = _quote(conn, symbol, *preferred_source)

        risk = evaluate_paper_entry(symbol=symbol, side=side, quantity_units=quantity, conn=conn)
        if not risk["approved"]:
            raise ValueError("Paper entry rejected by portfolio risk governor: " + "; ".join(risk["reasons"]))

        reference = quote["ask"] if side == "LONG" else quote["bid"]
        fill_price = reference * (1.0 + slip / 10000.0) if side == "LONG" else reference * (1.0 - slip / 10000.0)
        commission = quantity * fill_price * commission_rate / 10000.0
        now = _iso()
        order_id, position_id, fill_id = str(uuid4()), str(uuid4()), str(uuid4())
        conn.execute(
            """INSERT INTO live_paper_orders
            (order_id,idempotency_key,request_sha256,created_at,symbol,provider_id,broker_label,
             side,quantity_units,slippage_bps,commission_bps_per_side,quote_tick_id,quote_event_time,
             quote_age_seconds,reference_bid,reference_ask,fill_price,entry_commission,status,simulated)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
            (order_id,idempotency_key,request_hash,now,symbol,quote["provider_id"],quote["broker_label"],
             side,quantity,slip,commission_rate,quote["tick_id"],quote["event_time"],quote["age_seconds"],
             quote["bid"],quote["ask"],fill_price,commission,"SIMULATED_FILLED"),
        )
        conn.execute(
            """INSERT INTO live_paper_positions
            (position_id,order_id,opened_at,symbol,provider_id,broker_label,side,quantity_units,
             entry_price,entry_commission,status)
            VALUES(?,?,?,?,?,?,?,?,?,?, 'OPEN')""",
            (position_id,order_id,now,symbol,quote["provider_id"],quote["broker_label"],
             side,quantity,fill_price,commission),
        )
        fill_payload = {**request,"order_id":order_id,"position_id":position_id,
                       "reference_bid":quote["bid"],"reference_ask":quote["ask"],
                       "fill_price":fill_price,"commission":commission,
                       "quote_tick_id":quote["tick_id"],"quote_age_seconds":quote["age_seconds"],
                       "provider_id":quote["provider_id"],"broker_label":quote["broker_label"]}
        conn.execute(
            """INSERT INTO live_paper_fills
            (fill_id,idempotency_key,position_id,order_id,fill_type,created_at,symbol,provider_id,
             broker_label,side,quantity_units,fill_price,quote_tick_id,quote_event_time,quote_age_seconds,
             slippage_bps,commission_bps_per_side,commission,gross_pnl,net_pnl,payload_json)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,?)""",
            (fill_id,idempotency_key,position_id,order_id,"ENTRY",now,symbol,quote["provider_id"],
             quote["broker_label"],side,quantity,fill_price,quote["tick_id"],quote["event_time"],
             quote["age_seconds"],slip,commission_rate,commission,json.dumps(fill_payload,sort_keys=True)),
        )
        order = dict(conn.execute("SELECT * FROM live_paper_orders WHERE order_id=?",(order_id,)).fetchone())
        position = dict(conn.execute("SELECT * FROM live_paper_positions WHERE position_id=?",(position_id,)).fetchone())
    return {"order":order,"position":position,"replayed":False,"simulated":True,
            "pnl_currency": "quote currency", "live_trading_enabled": False}


def close_live_paper_position(
    *, position_id: str, slippage_bps: float, commission_bps_per_side: float,
    idempotency_key: str,
) -> dict:
    _ensure_schema()
    from .paper_circuit_breakers import ensure_circuit_schema
    ensure_circuit_schema()  # Create additive risk tables before opening the close transaction.
    slip, commission_rate = float(slippage_bps), float(commission_bps_per_side)
    if not (0 <= slip <= 1000 and 0 <= commission_rate <= 1000):
        raise ValueError("slippage_bps and commission_bps_per_side must each be between 0 and 1000")
    if not idempotency_key or not 8 <= len(idempotency_key) <= 128:
        raise ValueError("idempotency_key must contain 8 to 128 characters")
    active_source = _current_source()
    with db_session() as conn:
        replay = conn.execute(
            "SELECT * FROM live_paper_fills WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if replay:
            if replay["fill_type"] != "EXIT" or replay["position_id"] != position_id:
                raise ValueError("Idempotency key was already used for a different paper fill.")
            previous_payload = json.loads(replay["payload_json"])
            if (float(previous_payload.get("slippage_bps", -1)) != slip or
                    float(previous_payload.get("commission_bps_per_side", -1)) != commission_rate):
                raise ValueError("Idempotency key was already used with different close assumptions.")
            return {"fill":dict(replay),"replayed":True,"simulated":True}
        position = conn.execute(
            "SELECT * FROM live_paper_positions WHERE position_id=? AND status='OPEN'",(position_id,)
        ).fetchone()
        if not position:
            raise ValueError("Open live paper position not found.")
        if active_source is None:
            raise ValueError("The MT5 live market-data adapter is disconnected. Reconnect MT5 before closing a live paper position.")
        position_source = (str(position["provider_id"]), str(position["broker_label"]))
        if active_source != position_source:
            raise ValueError("The active MT5 broker source differs from the position entry source. Reconnect the original broker before closing this paper position.")
        quote = _quote(conn, position["symbol"], position["provider_id"], position["broker_label"])
        side = position["side"]
        reference = quote["bid"] if side == "LONG" else quote["ask"]
        fill_price = reference * (1.0 - slip / 10000.0) if side == "LONG" else reference * (1.0 + slip / 10000.0)
        quantity = float(position["quantity_units"])
        gross = ((fill_price - float(position["entry_price"])) * quantity
                 if side == "LONG" else (float(position["entry_price"]) - fill_price) * quantity)
        exit_commission = quantity * fill_price * commission_rate / 10000.0
        total_commission = float(position["entry_commission"]) + exit_commission
        net = gross - total_commission
        # Record close-time USD P&L in the same transaction as the simulated exit.
        from .paper_circuit_breakers import record_realized_close
        record_realized_close(conn=conn, position=position, net_pnl_quote=net,
                              close_quote=quote, quote_reader=_quote)
        now = _iso()
        fill_id = str(uuid4())
        payload = {
            "position_id":position_id,"order_id":position["order_id"],"symbol":position["symbol"],
            "side":side,"quantity_units":quantity,"reference_bid":quote["bid"],
            "reference_ask":quote["ask"],"fill_price":fill_price,"gross_pnl":gross,
            "entry_commission":float(position["entry_commission"]),"exit_commission":exit_commission,
            "total_commission":total_commission,"net_pnl":net,"pnl_currency":"quote currency",
            "quote_tick_id":quote["tick_id"],"quote_age_seconds":quote["age_seconds"],
            "provider_id":quote["provider_id"],"broker_label":quote["broker_label"],
            "slippage_bps":slip,"commission_bps_per_side":commission_rate,
        }
        conn.execute(
            """INSERT INTO live_paper_fills
            (fill_id,idempotency_key,position_id,order_id,fill_type,created_at,symbol,provider_id,
             broker_label,side,quantity_units,fill_price,quote_tick_id,quote_event_time,quote_age_seconds,
             slippage_bps,commission_bps_per_side,commission,gross_pnl,net_pnl,payload_json)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (fill_id,idempotency_key,position_id,position["order_id"],"EXIT",now,
             position["symbol"],quote["provider_id"],quote["broker_label"],side,quantity,fill_price,
             quote["tick_id"],quote["event_time"],quote["age_seconds"],slip,commission_rate,
             exit_commission,gross,net,json.dumps(payload,sort_keys=True)),
        )
        conn.execute(
            """UPDATE live_paper_positions SET closed_at=?,exit_price=?,exit_commission=?,
               gross_pnl=?,net_pnl=?,status='CLOSED',close_quote_tick_id=?,close_quote_event_time=?
               WHERE position_id=? AND status='OPEN'""",
            (now,fill_price,exit_commission,gross,net,quote["tick_id"],quote["event_time"],position_id),
        )
        fill = dict(conn.execute("SELECT * FROM live_paper_fills WHERE fill_id=?",(fill_id,)).fetchone())
    return {"fill":fill,"replayed":False,"simulated":True,"live_trading_enabled":False}


def live_paper_state(limit: int = 100) -> dict:
    _ensure_schema()
    bounded = max(1, min(int(limit), 500))
    with db_session() as conn:
        positions = conn.execute(
            "SELECT * FROM live_paper_positions ORDER BY opened_at DESC LIMIT ?",(bounded,)
        ).fetchall()
        orders = conn.execute(
            "SELECT * FROM live_paper_orders ORDER BY created_at DESC LIMIT ?",(bounded,)
        ).fetchall()
        fills = conn.execute(
            "SELECT * FROM live_paper_fills ORDER BY created_at DESC LIMIT ?",(bounded,)
        ).fetchall()
    return {"positions":[dict(x) for x in positions],"orders":[dict(x) for x in orders],
            "fills":[dict(x) for x in fills],"simulated_only":True,"live_trading_enabled":False}
