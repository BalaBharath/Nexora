import sqlite3
from datetime import datetime, timezone

import pytest

from apps.api.app.services.paper_circuit_breakers import (
    CIRCUIT_SCHEMA, calculate_realized_risk_metrics, evaluate_paper_circuit_breakers,
    record_realized_close,
)


def test_realized_daily_loss_and_drawdown_metrics():
    now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    events = [
        {"position_id": "p1", "closed_at": "2026-12-30T12:00:00+00:00", "net_pnl_usd": 100.0, "conversion_status": "VALID"},
        {"position_id": "p2", "closed_at": "2026-12-31T10:00:00+00:00", "net_pnl_usd": -250.0, "conversion_status": "VALID"},
    ]
    result = calculate_realized_risk_metrics(account_equity_usd=10_000,
        baseline_at="2026-12-30T00:00:00+00:00", events=events, now=now)
    assert result["today_realized_pnl_usd"] == -250.0
    assert result["today_realized_loss_percent"] == pytest.approx(2.4752475)
    assert result["realized_equity_usd"] == 9_850.0
    assert result["high_watermark_usd"] == 10_100.0
    assert result["realized_drawdown_percent"] == pytest.approx(2.4752475)


def test_unconverted_close_is_explicitly_reported():
    result = calculate_realized_risk_metrics(account_equity_usd=5_000,
        baseline_at="2026-12-31T00:00:00+00:00", events=[{
            "position_id": "p-bad", "closed_at": "2026-12-31T10:00:00+00:00",
            "net_pnl_usd": None, "conversion_status": "UNAVAILABLE",
        }], now=datetime(2026, 12, 31, 12, tzinfo=timezone.utc))
    assert result["unconverted_close_count"] == 1
    assert result["unconverted_positions"] == ["p-bad"]


def test_enabled_daily_limit_blocks_new_entries():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(CIRCUIT_SCHEMA)
    # This is an integration-style evaluator test: place the loss on the actual
    # current UTC day so it remains valid after midnight/year rollovers.
    closed_at = datetime.now(timezone.utc)
    baseline_at = closed_at.replace(hour=0, minute=0, second=0, microsecond=0)
    conn.execute("""INSERT INTO live_paper_risk_policy
        (policy_id,account_equity_usd,daily_loss_limit_percent,max_drawdown_percent,enabled,baseline_at,updated_at)
        VALUES(1,10000,2,10,1,?,?)""", (baseline_at.isoformat(), baseline_at.isoformat()))
    conn.execute("""INSERT INTO live_paper_realized_risk_events
        (event_id,position_id,closed_at,symbol,quote_currency,net_pnl_quote,quote_to_usd_rate,net_pnl_usd,
         conversion_status,conversion_symbol,conversion_tick_id,conversion_event_time,conversion_error)
        VALUES('e1','p1',?,'EURUSD','USD',-250,1,-250,'VALID','USD',NULL,NULL,NULL)""",
        (closed_at.isoformat(),))
    result = evaluate_paper_circuit_breakers(conn=conn)
    assert result["approved"] is False
    assert result["status"] == "BLOCKED"
    assert any("Daily realized-loss limit" in reason for reason in result["reasons"])
    conn.close()


def test_unconverted_event_fails_closed():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(CIRCUIT_SCHEMA)
    conn.execute("""INSERT INTO live_paper_risk_policy
        (policy_id,account_equity_usd,daily_loss_limit_percent,max_drawdown_percent,enabled,baseline_at,updated_at)
        VALUES(1,10000,3,10,1,'2026-12-31T00:00:00+00:00','2026-12-31T00:00:00+00:00')""")
    conn.execute("""INSERT INTO live_paper_realized_risk_events
        (event_id,position_id,closed_at,symbol,quote_currency,net_pnl_quote,conversion_status)
        VALUES('e1','p1','2026-12-31T10:00:00+00:00','USDJPY','JPY',-100,'UNAVAILABLE')""")
    result = evaluate_paper_circuit_breakers(conn=conn)
    assert result["approved"] is False
    assert result["unconverted_close_count"] == 1
    conn.close()


def test_close_time_conversion_records_quote_currency_pnl():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(CIRCUIT_SCHEMA)
    position = {"position_id": "pos-1", "symbol": "USDJPY"}
    close_quote = {"provider_id": "mt5", "broker_label": "demo", "bid": 150.0,
                   "ask": 150.02, "tick_id": "close-tick", "event_time": "2026-12-31T10:00:00Z"}
    result = record_realized_close(conn=conn, position=position, net_pnl_quote=-1500.0,
        close_quote=close_quote,
        quote_reader=lambda *_args: {"bid": 150.0, "ask": 150.02, "tick_id": "fx-tick",
                                    "event_time": "2026-12-31T10:00:00Z"})
    assert result["conversion_status"] == "VALID"
    assert result["net_pnl_usd"] == pytest.approx(-10.0, rel=1e-3)
    row = conn.execute("SELECT * FROM live_paper_realized_risk_events").fetchone()
    assert row["conversion_symbol"] == "USDJPY"
    assert row["quote_currency"] == "JPY"
    conn.close()


def test_portfolio_entry_preflight_respects_blocked_circuit_breaker(monkeypatch):
    from apps.api.app.services import portfolio_risk

    monkeypatch.setattr(portfolio_risk, "_open_positions", lambda _conn: [])
    monkeypatch.setattr(portfolio_risk, "evaluate_paper_circuit_breakers", lambda **_kwargs: {
        "approved": False, "enabled": True, "status": "BLOCKED",
        "reasons": ["Daily realized-loss limit reached."],
    })
    result = portfolio_risk.evaluate_paper_entry(
        symbol="EURUSD", side="LONG", quantity_units=1000, conn=object()
    )
    assert result["approved"] is False
    assert "Daily realized-loss limit reached." in result["reasons"]
    assert result["circuit_breaker"]["status"] == "BLOCKED"
