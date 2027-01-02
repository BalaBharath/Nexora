"""Realized-P&L paper circuit breakers with close-time USD conversion.

This service intentionally excludes unrealized P&L. Unconvertible historical
closes fail closed for new entries until the operator explicitly resets the
risk baseline.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4

from ..core.database import db_session
from ..domain.instruments import get_instrument

CIRCUIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_paper_risk_policy (
    policy_id INTEGER PRIMARY KEY CHECK(policy_id=1),
    account_equity_usd REAL NOT NULL,
    daily_loss_limit_percent REAL NOT NULL,
    max_drawdown_percent REAL NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    baseline_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS live_paper_realized_risk_events (
    event_id TEXT PRIMARY KEY,
    position_id TEXT NOT NULL UNIQUE,
    closed_at TEXT NOT NULL,
    symbol TEXT NOT NULL,
    quote_currency TEXT NOT NULL,
    net_pnl_quote REAL NOT NULL,
    quote_to_usd_rate REAL,
    net_pnl_usd REAL,
    conversion_status TEXT NOT NULL,
    conversion_symbol TEXT,
    conversion_tick_id TEXT,
    conversion_event_time TEXT,
    conversion_error TEXT
);
CREATE INDEX IF NOT EXISTS idx_live_paper_realized_risk_time
    ON live_paper_realized_risk_events(closed_at,position_id);
CREATE TRIGGER IF NOT EXISTS live_paper_realized_risk_events_no_update
    BEFORE UPDATE ON live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'live_paper_realized_risk_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS live_paper_realized_risk_events_no_delete
    BEFORE DELETE ON live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'live_paper_realized_risk_events are append-only'); END;
CREATE TABLE IF NOT EXISTS unified_live_paper_realized_risk_events (
    event_id TEXT PRIMARY KEY,
    fill_id TEXT NOT NULL UNIQUE,
    position_id TEXT NOT NULL,
    closed_at TEXT NOT NULL,
    symbol TEXT NOT NULL,
    quote_currency TEXT NOT NULL,
    net_pnl_quote REAL NOT NULL,
    quote_to_usd_rate REAL,
    net_pnl_usd REAL,
    conversion_status TEXT NOT NULL,
    conversion_symbol TEXT,
    conversion_tick_id TEXT,
    conversion_event_time TEXT,
    conversion_error TEXT
);
CREATE INDEX IF NOT EXISTS idx_unified_live_paper_realized_risk_time
    ON unified_live_paper_realized_risk_events(closed_at,position_id,fill_id);
CREATE TRIGGER IF NOT EXISTS unified_live_paper_realized_risk_events_no_update
    BEFORE UPDATE ON unified_live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'unified_live_paper_realized_risk_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS unified_live_paper_realized_risk_events_no_delete
    BEFORE DELETE ON unified_live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'unified_live_paper_realized_risk_events are append-only'); END;
"""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None = None) -> str:
    return (value or utc_now()).isoformat()


def ensure_circuit_schema(conn=None) -> None:
    if conn is not None:
        conn.executescript(CIRCUIT_SCHEMA)
        return
    with db_session() as owned:
        owned.executescript(CIRCUIT_SCHEMA)


def _parse_time(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def calculate_realized_risk_metrics(*, account_equity_usd: float,
                                    baseline_at: str | datetime,
                                    events: list[dict[str, Any]],
                                    now: datetime | None = None) -> dict[str, Any]:
    """Pure realized-equity/daily-loss/drawdown calculation for tests and API."""
    equity0 = float(account_equity_usd)
    if not math.isfinite(equity0) or equity0 <= 0:
        raise ValueError("account_equity_usd must be finite and positive")
    baseline = _parse_time(baseline_at)
    current = (now or utc_now()).astimezone(timezone.utc)
    eligible = [dict(item) for item in events if _parse_time(item["closed_at"]) >= baseline]
    eligible.sort(key=lambda item: (_parse_time(item["closed_at"]), str(item.get("position_id", ""))))
    unconverted = [item for item in eligible if item.get("conversion_status") != "VALID" or item.get("net_pnl_usd") is None]
    day_start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    daily_events = [item for item in eligible if _parse_time(item["closed_at"]) >= day_start]
    prior_events = [item for item in eligible if _parse_time(item["closed_at"]) < day_start]
    prior_pnl = sum(float(item["net_pnl_usd"]) for item in prior_events
                    if item.get("conversion_status") == "VALID" and item.get("net_pnl_usd") is not None)
    day_start_equity = equity0 + prior_pnl
    daily_pnl = sum(float(item["net_pnl_usd"]) for item in daily_events
                    if item.get("conversion_status") == "VALID" and item.get("net_pnl_usd") is not None)
    current_equity = equity0
    high_watermark = equity0
    max_drawdown = 0.0
    for item in eligible:
        if item.get("conversion_status") != "VALID" or item.get("net_pnl_usd") is None:
            continue
        current_equity += float(item["net_pnl_usd"])
        high_watermark = max(high_watermark, current_equity)
        if high_watermark > 0:
            max_drawdown = max(max_drawdown, max(0.0, (high_watermark-current_equity)/high_watermark*100.0))
    daily_loss_percent = max(0.0, -daily_pnl / day_start_equity * 100.0) if day_start_equity > 0 else 0.0
    return {
        "baseline_at": baseline.isoformat(), "current_utc_date": current.date().isoformat(),
        "account_equity_usd_at_baseline": round(equity0, 8),
        "realized_equity_usd": round(current_equity, 8),
        "high_watermark_usd": round(high_watermark, 8),
        "day_start_realized_equity_usd": round(day_start_equity, 8),
        "today_realized_pnl_usd": round(daily_pnl, 8),
        "today_realized_loss_percent": round(daily_loss_percent, 6),
        "realized_drawdown_percent": round(max_drawdown, 6),
        "converted_close_count": sum(1 for item in eligible if item.get("conversion_status") == "VALID"),
        "unconverted_close_count": len(unconverted),
        "unconverted_positions": [str(item.get("position_id", "")) for item in unconverted],
        "pnl_scope": "REALIZED_ONLY_UNREALIZED_EXCLUDED",
        "current_equity_is_realized_only": True,
    }


def record_realized_close(*, conn, position, net_pnl_quote: float,
                          close_quote: dict[str, Any], quote_reader: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    """Persist USD-converted realized P&L inside the paper-close transaction."""
    # Caller initializes this schema before opening the live-paper close transaction.
    instrument = get_instrument(str(position["symbol"]))
    if instrument is None:
        return {"conversion_status": "UNAVAILABLE", "error": "Unknown instrument"}
    quote_currency = str(instrument["quote"]).upper()
    conversion_symbol = None if quote_currency == "USD" else f"USD{quote_currency}"
    rate = 1.0
    conversion_tick_id = None
    conversion_event_time = None
    conversion_status = "VALID"
    conversion_error = None
    try:
        if conversion_symbol:
            if conversion_symbol == str(position["symbol"]).upper():
                conversion_quote = close_quote
            else:
                conversion_quote = quote_reader(
                    conn, conversion_symbol, close_quote["provider_id"], close_quote["broker_label"]
                )
            mid = (float(conversion_quote["bid"]) + float(conversion_quote["ask"])) / 2.0
            if not math.isfinite(mid) or mid <= 0:
                raise ValueError("USD cross quote has an invalid mid-price")
            rate = 1.0 / mid
            conversion_tick_id = conversion_quote.get("tick_id")
            conversion_event_time = conversion_quote.get("event_time")
        pnl_usd = float(net_pnl_quote) * rate
        if not math.isfinite(pnl_usd):
            raise ValueError("Converted P&L is non-finite")
    except Exception as exc:  # Closing a position must not be blocked by FX conversion failure.
        conversion_status = "UNAVAILABLE"
        conversion_error = str(exc)[:500]
        rate = None
        pnl_usd = None
    closed_at = _iso()
    conn.execute(
        """INSERT INTO live_paper_realized_risk_events
           (event_id,position_id,closed_at,symbol,quote_currency,net_pnl_quote,
            quote_to_usd_rate,net_pnl_usd,conversion_status,conversion_symbol,
            conversion_tick_id,conversion_event_time,conversion_error)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (str(uuid4()), str(position["position_id"]), closed_at, str(position["symbol"]),
         quote_currency, float(net_pnl_quote), rate, pnl_usd, conversion_status,
         conversion_symbol or "USD", conversion_tick_id, conversion_event_time, conversion_error),
    )
    return {"conversion_status": conversion_status, "net_pnl_usd": pnl_usd,
            "quote_currency": quote_currency, "quote_to_usd_rate": rate,
            "conversion_error": conversion_error}


def record_unified_realized_fill(*, conn, fill_id: str, position,
                                  net_pnl_quote: float, close_quote: dict[str, Any],
                                  quote_reader: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    """Append realized USD P&L for one unified Live-Paper exit fill.

    One event is stored per exit fill so partial reductions affect daily-loss and
    drawdown checks immediately. The caller allocates entry commission to the
    exited quantity before calling this function.
    """
    instrument = get_instrument(str(position["symbol"]))
    if instrument is None:
        quote_currency = "UNKNOWN"
        conversion_status = "UNAVAILABLE"
        conversion_error = "Unknown instrument"
        conversion_symbol = None
        rate = None
        pnl_usd = None
        conversion_tick_id = None
        conversion_event_time = None
    else:
        quote_currency = str(instrument["quote"]).upper()
        conversion_symbol = None if quote_currency == "USD" else f"USD{quote_currency}"
        rate = 1.0
        conversion_tick_id = None
        conversion_event_time = None
        conversion_status = "VALID"
        conversion_error = None
        try:
            if conversion_symbol:
                if conversion_symbol == str(position["symbol"]).upper():
                    conversion_quote = close_quote
                else:
                    conversion_quote = quote_reader(
                        conn, conversion_symbol, close_quote["provider_id"], close_quote["broker_label"]
                    )
                mid = (float(conversion_quote["bid"]) + float(conversion_quote["ask"])) / 2.0
                if not math.isfinite(mid) or mid <= 0:
                    raise ValueError("USD cross quote has an invalid mid-price")
                rate = 1.0 / mid
                conversion_tick_id = conversion_quote.get("tick_id")
                conversion_event_time = conversion_quote.get("event_time")
            pnl_usd = float(net_pnl_quote) * rate
            if not math.isfinite(pnl_usd):
                raise ValueError("Converted P&L is non-finite")
        except Exception as exc:
            conversion_status = "UNAVAILABLE"
            conversion_error = str(exc)[:500]
            rate = None
            pnl_usd = None

    closed_at = _iso()
    conn.execute(
        """INSERT INTO unified_live_paper_realized_risk_events
           (event_id,fill_id,position_id,closed_at,symbol,quote_currency,net_pnl_quote,
            quote_to_usd_rate,net_pnl_usd,conversion_status,conversion_symbol,
            conversion_tick_id,conversion_event_time,conversion_error)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (str(uuid4()), str(fill_id), str(position["position_id"]), closed_at,
         str(position["symbol"]), quote_currency, float(net_pnl_quote), rate, pnl_usd,
         conversion_status, conversion_symbol or "USD", conversion_tick_id,
         conversion_event_time, conversion_error),
    )
    return {"fill_id": str(fill_id), "conversion_status": conversion_status,
            "net_pnl_usd": pnl_usd, "quote_currency": quote_currency,
            "quote_to_usd_rate": rate, "conversion_error": conversion_error}


def _read_policy(conn) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM live_paper_risk_policy WHERE policy_id=1").fetchone()
    return dict(row) if row else None


def evaluate_paper_circuit_breakers(*, conn=None) -> dict[str, Any]:
    """Fail-closed entry gate when an enabled, configured realized-risk limit trips."""
    if conn is None:
        ensure_circuit_schema()
        with db_session() as owned:
            return evaluate_paper_circuit_breakers(conn=owned)
    # The application lifespan creates this schema before request transactions.
    # Do not use executescript() on a caller-owned connection: sqlite3 may commit it.
    try:
        policy = _read_policy(conn)
    except Exception as exc:
        if "no such table" in str(exc).lower():
            return {"approved": True, "enabled": False, "status": "NOT_CONFIGURED",
                    "reasons": [], "live_trading_enabled": False}
        raise
    if not policy or not bool(policy["enabled"]):
        return {"approved": True, "enabled": False, "status": "NOT_CONFIGURED",
                "reasons": [], "live_trading_enabled": False}
    events = [dict(row) for row in conn.execute(
        "SELECT * FROM live_paper_realized_risk_events WHERE closed_at>=? ORDER BY closed_at,event_id",
        (policy["baseline_at"],),
    ).fetchall()]
    events.extend(dict(row) for row in conn.execute(
        "SELECT * FROM unified_live_paper_realized_risk_events WHERE closed_at>=? ORDER BY closed_at,event_id",
        (policy["baseline_at"],),
    ).fetchall())
    metrics = calculate_realized_risk_metrics(
        account_equity_usd=policy["account_equity_usd"],
        baseline_at=policy["baseline_at"], events=events,
    )
    reasons: list[str] = []
    if metrics["unconverted_close_count"]:
        reasons.append("Circuit breaker cannot verify all realized closes in USD; reset the baseline after reviewing the unconverted close records.")
    if metrics["today_realized_loss_percent"] >= float(policy["daily_loss_limit_percent"]):
        reasons.append(f"Daily realized-loss limit reached ({metrics['today_realized_loss_percent']:.3f}% >= {float(policy['daily_loss_limit_percent']):.3f}%).")
    if metrics["realized_drawdown_percent"] >= float(policy["max_drawdown_percent"]):
        reasons.append(f"Realized drawdown limit reached ({metrics['realized_drawdown_percent']:.3f}% >= {float(policy['max_drawdown_percent']):.3f}%).")
    return {"approved": not reasons, "enabled": True,
            "status": "BLOCKED" if reasons else "WITHIN_LIMITS", "reasons": reasons,
            "policy": {"account_equity_usd": float(policy["account_equity_usd"]),
                       "daily_loss_limit_percent": float(policy["daily_loss_limit_percent"]),
                       "max_drawdown_percent": float(policy["max_drawdown_percent"]),
                       "baseline_at": policy["baseline_at"]},
            **metrics, "live_trading_enabled": False}


def configure_paper_circuit_breakers(*, account_equity_usd: float,
                                     daily_loss_limit_percent: float,
                                     max_drawdown_percent: float,
                                     enabled: bool = True,
                                     acknowledge_baseline_reset: bool = False) -> dict[str, Any]:
    values = {"account_equity_usd": account_equity_usd,
              "daily_loss_limit_percent": daily_loss_limit_percent,
              "max_drawdown_percent": max_drawdown_percent}
    parsed: dict[str, float] = {}
    for name, raw in values.items():
        try:
            value = float(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"{name} must be a finite number") from exc
        if not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number")
        parsed[name] = value
    if not 0 < parsed["account_equity_usd"] <= 100_000_000:
        raise ValueError("account_equity_usd must be greater than zero and no more than 100,000,000")
    if not 0.1 <= parsed["daily_loss_limit_percent"] <= 20:
        raise ValueError("daily_loss_limit_percent must be between 0.1 and 20")
    if not 0.1 <= parsed["max_drawdown_percent"] <= 50:
        raise ValueError("max_drawdown_percent must be between 0.1 and 50")
    ensure_circuit_schema()
    now = _iso()
    with db_session() as conn:
        existing = _read_policy(conn)
        if existing and not acknowledge_baseline_reset:
            raise ValueError("A policy already exists. Confirm baseline reset explicitly before changing its equity or limits.")
        conn.execute(
            """INSERT INTO live_paper_risk_policy
               (policy_id,account_equity_usd,daily_loss_limit_percent,max_drawdown_percent,enabled,baseline_at,updated_at)
               VALUES(1,?,?,?,?,?,?)
               ON CONFLICT(policy_id) DO UPDATE SET
                 account_equity_usd=excluded.account_equity_usd,
                 daily_loss_limit_percent=excluded.daily_loss_limit_percent,
                 max_drawdown_percent=excluded.max_drawdown_percent,
                 enabled=excluded.enabled,baseline_at=excluded.baseline_at,updated_at=excluded.updated_at""",
            (parsed["account_equity_usd"], parsed["daily_loss_limit_percent"],
             parsed["max_drawdown_percent"], int(bool(enabled)), now, now),
        )
    return get_paper_circuit_breaker_snapshot()


def get_paper_circuit_breaker_snapshot() -> dict[str, Any]:
    ensure_circuit_schema()
    with db_session() as conn:
        policy = _read_policy(conn)
        recent = [dict(row) for row in conn.execute(
            "SELECT * FROM live_paper_realized_risk_events ORDER BY closed_at DESC LIMIT 30"
        ).fetchall()]
        recent.extend(dict(row) for row in conn.execute(
            "SELECT * FROM unified_live_paper_realized_risk_events ORDER BY closed_at DESC LIMIT 30"
        ).fetchall())
        recent = sorted(recent, key=lambda item: (str(item.get("closed_at") or ""),
                                                   str(item.get("event_id") or "")), reverse=True)[:30]
        status = evaluate_paper_circuit_breakers(conn=conn)
    return {"configured": bool(policy), "policy": policy, "status": status,
            "recent_realized_closes": recent,
            "notes": [
                "Only live-paper closes recorded after the active baseline are counted.",
                "Daily loss and drawdown use realized net P&L converted to USD at close time.",
                "Unrealized open-position P&L, financing and margin are excluded.",
                "An unavailable close-time conversion blocks new entries until the baseline is explicitly reset.",
                "Historical-paper and real broker accounts are not governed by this policy.",
            ], "live_trading_enabled": False}
