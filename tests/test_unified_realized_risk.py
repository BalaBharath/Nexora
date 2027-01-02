import sqlite3
from datetime import datetime, timedelta, timezone

from apps.api.app.services.paper_circuit_breakers import (
    CIRCUIT_SCHEMA,
    calculate_realized_risk_metrics,
    evaluate_paper_circuit_breakers,
    record_unified_realized_fill,
)


def _connection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(CIRCUIT_SCHEMA)
    return conn


def _close_quote(symbol="EURUSD"):
    return {
        "provider_id": "mt5",
        "broker_label": "demo",
        "bid": 1.09 if symbol == "EURUSD" else 150.0,
        "ask": 1.0902 if symbol == "EURUSD" else 150.02,
        "tick_id": "tick-close",
        "event_time": "2027-01-02T10:00:00+00:00",
    }


def test_unified_partial_exit_events_are_append_only_per_fill_and_feed_metrics():
    conn = _connection()
    position = {"position_id": "position-1", "symbol": "EURUSD"}
    for fill_id, pnl in (("fill-1", -60.0), ("fill-2", -40.0)):
        record_unified_realized_fill(
            conn=conn,
            fill_id=fill_id,
            position=position,
            net_pnl_quote=pnl,
            close_quote=_close_quote(),
            quote_reader=lambda *_args: None,
        )
    rows = [dict(row) for row in conn.execute(
        "SELECT * FROM unified_live_paper_realized_risk_events ORDER BY closed_at,event_id"
    ).fetchall()]
    assert len(rows) == 2
    assert {row["position_id"] for row in rows} == {"position-1"}
    assert all(row["conversion_status"] == "VALID" for row in rows)
    now = datetime.now(timezone.utc)
    metrics = calculate_realized_risk_metrics(
        account_equity_usd=10_000,
        baseline_at=now - timedelta(days=1),
        events=rows,
        now=now,
    )
    assert metrics["today_realized_pnl_usd"] == -100.0
    assert metrics["today_realized_loss_percent"] == 1.0

    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    conn.execute(
        """INSERT INTO live_paper_risk_policy
           (policy_id,account_equity_usd,daily_loss_limit_percent,max_drawdown_percent,enabled,baseline_at,updated_at)
           VALUES(1,10000,0.9,5,1,?,?)""",
        (day_start.isoformat(), day_start.isoformat()),
    )
    # A legacy loss and two unified partial exits are evaluated as one account.
    conn.execute(
        """INSERT INTO live_paper_realized_risk_events
           (event_id,position_id,closed_at,symbol,quote_currency,net_pnl_quote,quote_to_usd_rate,net_pnl_usd,conversion_status,conversion_symbol)
           VALUES('legacy-event','legacy-position',?,'EURUSD','USD',-25,1,-25,'VALID','USD')""",
        (now.isoformat(),),
    )
    combined = evaluate_paper_circuit_breakers(conn=conn)
    assert combined["approved"] is False
    assert any("Daily realized-loss limit" in reason for reason in combined["reasons"])
    conn.close()


def test_unified_realized_fill_records_unavailable_currency_conversion():
    conn = _connection()
    result = record_unified_realized_fill(
        conn=conn,
        fill_id="fill-jpy-1",
        position={"position_id": "position-unknown", "symbol": "EURJPY"},
        net_pnl_quote=-1500.0,
        close_quote=_close_quote("USDJPY"),
        quote_reader=lambda *_args: (_ for _ in ()).throw(RuntimeError("conversion quote unavailable")),
    )
    row = conn.execute(
        "SELECT * FROM unified_live_paper_realized_risk_events WHERE fill_id='fill-jpy-1'"
    ).fetchone()
    assert result["conversion_status"] == "UNAVAILABLE"
    assert row["conversion_status"] == "UNAVAILABLE"
    assert row["conversion_error"] == "Unknown instrument"
    conn.close()
