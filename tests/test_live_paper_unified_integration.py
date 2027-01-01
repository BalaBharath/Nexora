from datetime import datetime, timezone

def test_existing_live_paper_endpoint_uses_shared_build_5_4_ledger(client, monkeypatch):
    from apps.api.app.services import unified_paper, portfolio_risk

    def quote(_conn, symbol, source):
        stamp = datetime.now(timezone.utc).isoformat()
        return {
            "bid": 1.1000, "ask": 1.1002, "event_time": stamp, "available_at": stamp,
            "provider_id": source[0], "broker_label": source[1], "source_name": source[0],
            "quote_id": f"{symbol}-fixture-tick", "quote_age_seconds": 0.1,
        }

    monkeypatch.setattr(unified_paper, "_live_source", lambda: ("fixture-provider", "fixture-broker"))
    monkeypatch.setattr(unified_paper, "_live_quote", quote)
    monkeypatch.setattr(portfolio_risk, "evaluate_paper_entry", lambda **kwargs: {
        "approved": True, "reasons": [], "live_trading_enabled": False,
    })

    opened = client.post("/api/live-market/paper/orders", json={
        "symbol": "EURUSD", "side": "LONG", "quantity_units": 1000,
        "slippage_bps": 0.5, "commission_bps_per_side": 2,
        "idempotency_key": "live-entry-0001",
    })
    assert opened.status_code == 200, opened.text
    position = opened.json()["position"]
    assert position["entry_price"] > 1.1002
    assert position["status"] == "OPEN"

    state = client.get("/api/live-market/paper/state")
    assert state.status_code == 200
    assert state.json()["ledger"] == "BUILD_5_4_UNIFIED_PLUS_READ_ONLY_LEGACY_HISTORY"
    assert any(item["position_id"] == position["position_id"] for item in state.json()["positions"])

    closed = client.post(f"/api/live-market/paper/positions/{position['position_id']}/close", json={
        "slippage_bps": 0.5, "commission_bps_per_side": 2,
        "idempotency_key": "live-close-0001",
    })
    assert closed.status_code == 200, closed.text
    assert closed.json()["position"]["status"] == "CLOSED"
    assert closed.json()["live_trading_enabled"] is False
