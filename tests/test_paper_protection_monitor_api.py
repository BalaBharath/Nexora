from apps.api.app.api import paper_protection_monitor as api_module


def test_monitor_status_endpoint_is_registered(client, monkeypatch):
    monkeypatch.setattr(api_module.paper_protection_monitor, "status", lambda: {
        "state": "STOPPED", "running": False, "live_trading_enabled": False,
    })
    response = client.get("/api/risk/protection/monitor")
    assert response.status_code == 200
    assert response.json()["running"] is False


def test_batch_protection_endpoint_is_registered(client, monkeypatch):
    monkeypatch.setattr(api_module, "check_all_protections", lambda **_kwargs: {
        "status": "COMPLETE", "protected_position_count": 0,
        "checked_count": 0, "triggered_count": 0, "error_count": 0,
        "results": [], "live_trading_enabled": False,
    })
    response = client.post("/api/risk/protection/check-all", json={
        "slippage_bps": 0, "commission_bps_per_side": 0,
    })
    assert response.status_code == 200
    assert response.json()["status"] == "COMPLETE"


def test_monitor_start_rejects_bad_interval(client):
    response = client.post("/api/risk/protection/monitor/start", json={
        "interval_seconds": 0, "slippage_bps": 0, "commission_bps_per_side": 0,
    })
    assert response.status_code == 422
