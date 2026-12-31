from apps.api.app.api import portfolio_risk as risk_api


def test_size_endpoint_returns_manual_risk_sizing_proposal(client, monkeypatch):
    expected = {
        "symbol": "EURUSD", "side": "LONG", "quantity_units": 20000,
        "position_preflight_approved": True, "live_trading_enabled": False,
    }
    monkeypatch.setattr(risk_api, "calculate_live_paper_size", lambda **_kwargs: expected)
    response = client.post("/api/risk/size", json={
        "symbol": "EURUSD", "side": "LONG", "account_equity_usd": 10000,
        "risk_percent": 1.0, "stop_loss_price": 1.095,
    })
    assert response.status_code == 200
    assert response.json() == expected


def test_size_endpoint_rejects_risk_over_two_percent(client):
    response = client.post("/api/risk/size", json={
        "symbol": "EURUSD", "side": "LONG", "account_equity_usd": 10000,
        "risk_percent": 2.01, "stop_loss_price": 1.095,
    })
    assert response.status_code == 422
