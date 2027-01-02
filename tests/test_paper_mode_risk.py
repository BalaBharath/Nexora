from apps.api.app.core.database import db_session
from apps.api.app.services.paper_mode_risk import (
    evaluate_paper_entry_risk,
    paper_mode_risk_snapshot,
)


def _quote(minute, bid=1.1000, ask=1.1002):
    stamp = f"2027-01-01T00:{minute:02d}:00+00:00"
    return {
        "bid": bid, "ask": ask, "event_time": stamp, "available_at": stamp,
        "provider_id": "fixture-provider", "source_name": "fixture-provider",
        "broker_label": "fixture-broker", "quote_id": f"risk-mode-{minute}",
    }


def _pending(client, *, symbol, key, portfolio):
    response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": symbol, "side": "LONG",
        "quantity_units": 100, "idempotency_key": key,
        "decision_time": "2027-01-01T00:00:00Z", "source_name": "fixture-provider",
        "portfolio_key": portfolio,
    })
    assert response.status_code == 200, response.text
    return response.json()["order"]


def test_historical_position_limits_are_scoped_to_one_portfolio_and_mode(client):
    _pending(client, symbol="EURUSD", key="mode-risk-eurusd", portfolio="book-a")
    _pending(client, symbol="GBPUSD", key="mode-risk-gbpusd", portfolio="book-a")

    snapshot_a = paper_mode_risk_snapshot(mode="HISTORICAL_PAPER", portfolio_key="book-a")
    snapshot_b = paper_mode_risk_snapshot(mode="HISTORICAL_PAPER", portfolio_key="book-b")

    assert snapshot_a["counted_exposure_slots"] == 2
    assert snapshot_a["pending_entry_count"] == 2
    assert snapshot_a["scope"] == "ONE_HISTORICAL_PAPER_PORTFOLIO"
    assert snapshot_b["counted_exposure_slots"] == 0


def test_historical_duplicate_pair_is_rejected_inside_same_book(client):
    _pending(client, symbol="EURUSD", key="mode-risk-duplicate-1", portfolio="duplicate-book")
    result = evaluate_paper_entry_risk(
        mode="HISTORICAL_PAPER", symbol="EURUSD", side="SHORT", quantity_units=100,
        portfolio_key="duplicate-book",
    )
    assert result["approved"] is False
    assert any("open EURUSD" in reason for reason in result["reasons"])


def test_historical_other_book_can_research_same_pair(client):
    _pending(client, symbol="EURUSD", key="mode-risk-isolated-1", portfolio="isolated-a")
    result = evaluate_paper_entry_risk(
        mode="HISTORICAL_PAPER", symbol="EURUSD", side="SHORT", quantity_units=100,
        portfolio_key="isolated-b",
    )
    assert result["approved"] is True


def test_historical_pending_orders_count_toward_five_position_limit(client):
    symbols = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD"]
    for index, symbol in enumerate(symbols):
        order = _pending(
            client, symbol=symbol, key=f"mode-risk-slot-{index:02d}", portfolio="five-slot-book",
        )
        assert order["status"] == "ACCEPTED"

    sixth = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": "USDCHF", "side": "LONG",
        "quantity_units": 100, "idempotency_key": "mode-risk-sixth-slot",
        "decision_time": "2027-01-01T00:00:00Z", "source_name": "fixture-provider",
        "portfolio_key": "five-slot-book",
    })
    assert sixth.status_code == 200, sixth.text
    assert sixth.json()["order"]["status"] == "REJECTED"
    assert "position limit reached" in sixth.json()["order"]["rejection_reason"]


def test_partially_filled_entry_counts_its_position_once_not_position_plus_order(client):
    order = _pending(client, symbol="EURUSD", key="mode-risk-partial-entry", portfolio="partial-book")
    filled = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 40, "idempotency_key": "mode-risk-partial-fill", "quote": _quote(1),
    })
    assert filled.status_code == 200, filled.text

    snapshot = paper_mode_risk_snapshot(mode="HISTORICAL_PAPER", portfolio_key="partial-book")
    assert snapshot["open_position_count"] == 1
    assert snapshot["pending_entry_count"] == 0
    assert snapshot["counted_exposure_slots"] == 1


def test_live_entry_gate_delegates_to_existing_account_governor(monkeypatch):
    from apps.api.app.services import portfolio_risk

    calls = []
    def fake_evaluate(**kwargs):
        calls.append(kwargs)
        return {"approved": False, "reasons": ["existing live account policy blocked"],
                "live_trading_enabled": False}

    monkeypatch.setattr(portfolio_risk, "evaluate_paper_entry", fake_evaluate)
    result = evaluate_paper_entry_risk(
        mode="LIVE_PAPER", symbol="EURUSD", side="LONG", quantity_units=100,
        portfolio_key="ignored-live-book",
    )
    assert result["approved"] is False
    assert result["mode"] == "LIVE_PAPER"
    assert result["scope"] == "CONNECTED_LIVE_PAPER_ACCOUNT"
    assert len(calls) == 1
    assert "conn" in calls[0]


def test_mode_risk_api_exposes_historical_portfolio_snapshot(client):
    _pending(client, symbol="EURUSD", key="mode-risk-api-order", portfolio="api-risk-book")
    response = client.get(
        "/api/paper-engine/risk",
        params={"mode": "HISTORICAL_PAPER", "portfolio_key": "api-risk-book"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["counted_exposure_slots"] == 1
    assert response.json()["live_trading_enabled"] is False


def test_mode_risk_snapshot_does_not_mutate_order_or_position_ledgers(client):
    _pending(client, symbol="EURUSD", key="mode-risk-immutable", portfolio="immutable-book")
    with db_session() as conn:
        before_orders = [dict(row) for row in conn.execute(
            "SELECT * FROM paper_engine_orders ORDER BY order_id"
        ).fetchall()]
        before_positions = [dict(row) for row in conn.execute(
            "SELECT * FROM paper_engine_positions ORDER BY position_id"
        ).fetchall()]

    paper_mode_risk_snapshot(mode="HISTORICAL_PAPER", portfolio_key="immutable-book")

    with db_session() as conn:
        after_orders = [dict(row) for row in conn.execute(
            "SELECT * FROM paper_engine_orders ORDER BY order_id"
        ).fetchall()]
        after_positions = [dict(row) for row in conn.execute(
            "SELECT * FROM paper_engine_positions ORDER BY position_id"
        ).fetchall()]
    assert before_orders == after_orders
    assert before_positions == after_positions
