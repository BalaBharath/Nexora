def _quote(minute, bid=1.1000, ask=1.1002):
    stamp = f"2027-01-01T00:{minute:02d}:00+00:00"
    return {"bid": bid, "ask": ask, "event_time": stamp, "available_at": stamp,
            "provider_id": "fixture-provider", "source_name": "fixture-provider",
            "broker_label": "fixture-broker", "quote_id": f"tick-{minute}"}

def _order(client, key="paper-order-0001"):
    response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": "EURUSD", "side": "LONG",
        "quantity_units": 100, "idempotency_key": key,
        "decision_time": "2027-01-01T00:00:00Z", "strategy_id": "rsi_reversion",
        "decision_id": "fixture-decision-1", "source_name": "fixture-provider",
        "portfolio_key": "controlled-replay", "commission_bps_per_side": 2,
        "slippage_bps_per_side": 0.5,
    })
    assert response.status_code == 200, response.text
    return response.json()["order"]

def test_shared_historical_paper_lifecycle_partial_fill_cancel_protect_close(client):
    order = _order(client)
    assert order["status"] == "ACCEPTED"
    partial = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 40, "idempotency_key": "paper-fill-0001", "quote": _quote(1),
    })
    assert partial.status_code == 200, partial.text
    data = partial.json()
    assert data["order"]["status"] == "PARTIALLY_FILLED"
    assert data["position"]["open_quantity_units"] == 40
    position_id = data["position"]["position_id"]
    cancelled = client.post(f"/api/paper-engine/orders/{order['order_id']}/cancel",
                            json={"reason": "fixture leaves 60 units unfilled"})
    assert cancelled.status_code == 200
    assert cancelled.json()["order"]["status"] == "CANCELLED"
    assert cancelled.json()["order"]["filled_quantity"] == 40
    protected = client.post(f"/api/paper-engine/positions/{position_id}/protect",
                            json={"stop_loss_price": 1.09, "take_profit_price": 1.12})
    assert protected.status_code == 200
    assert protected.json()["position"]["status"] == "PROTECTED"
    closed = client.post(f"/api/paper-engine/positions/{position_id}/close", json={
        "idempotency_key": "paper-close-0001", "quote": _quote(2, bid=1.1010, ask=1.1012),
    })
    assert closed.status_code == 200, closed.text
    assert closed.json()["order"]["status"] == "FILLED"
    assert closed.json()["position"]["status"] == "CLOSED"
    assert closed.json()["position"]["open_quantity_units"] == 0
    payload = client.get("/api/paper-engine/state").json()
    assert payload["simulated_only"] is True
    assert payload["live_trading_enabled"] is False
    assert {event["event_type"] for event in payload["events"]} >= {
        "SUBMITTED", "ACCEPTED", "PARTIALLY_FILLED", "CANCELLED", "PROTECTED", "FILLED", "CLOSED"
    }

def test_paper_engine_rejects_historical_future_leaking_fill(client):
    order = _order(client, "paper-order-0002")
    early = _quote(0)
    early["event_time"] = "2026-01-01T23:59:00+00:00"
    early["available_at"] = "2026-01-01T23:59:00+00:00"
    response = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100, "idempotency_key": "paper-fill-0002", "quote": early,
    })
    assert response.status_code == 400
    assert "Future-data leakage blocked" in response.json()["detail"]

def test_paper_engine_rejects_idempotency_key_reuse_with_changed_order(client):
    _order(client, "paper-order-0003")
    response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": "EURUSD", "side": "SHORT",
        "quantity_units": 100, "idempotency_key": "paper-order-0003",
        "decision_time": "2027-01-01T00:00:00Z", "strategy_id": "rsi_reversion",
        "source_name": "fixture-provider", "portfolio_key": "controlled-replay",
    })
    assert response.status_code == 400
    assert "Idempotency key" in response.json()["detail"]

def test_real_execution_mode_is_not_accepted_by_unified_paper_engine(client):
    response = client.post("/api/paper-engine/orders", json={
        "mode": "LIVE_REAL", "symbol": "EURUSD", "side": "LONG",
        "quantity_units": 100, "idempotency_key": "paper-real-0001",
        "decision_time": "2027-01-01T00:00:00Z",
    })
    assert response.status_code == 422
