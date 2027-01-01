
def test_protection_and_circuit_breaker_routes_are_registered(client):
    protection = client.get("/api/risk/protection")
    circuit = client.get("/api/risk/circuit-breaker")
    exposure = client.get("/api/risk/currency-exposure")
    assert protection.status_code == 200
    assert protection.json()["items"] == []
    assert circuit.status_code == 200
    assert circuit.json()["configured"] is False
    assert exposure.status_code == 200
    assert exposure.json()["status"] == "UNAVAILABLE"


def test_circuit_breaker_configuration_is_persisted(client):
    response = client.post("/api/risk/circuit-breaker/configure", json={
        "account_equity_usd": 10_000,
        "daily_loss_limit_percent": 3.0,
        "max_drawdown_percent": 10.0,
        "enabled": True,
        "acknowledge_baseline_reset": False,
    })
    assert response.status_code == 200
    assert response.json()["configured"] is True
    assert response.json()["status"]["enabled"] is True
    assert response.json()["policy"]["daily_loss_limit_percent"] == 3.0


def test_changing_existing_circuit_baseline_requires_acknowledgement(client):
    initial = client.post("/api/risk/circuit-breaker/configure", json={
        "account_equity_usd": 10_000, "daily_loss_limit_percent": 3.0,
        "max_drawdown_percent": 10.0,
    })
    assert initial.status_code == 200
    blocked = client.post("/api/risk/circuit-breaker/configure", json={
        "account_equity_usd": 12_000, "daily_loss_limit_percent": 2.0,
        "max_drawdown_percent": 8.0,
    })
    assert blocked.status_code == 400
    allowed = client.post("/api/risk/circuit-breaker/configure", json={
        "account_equity_usd": 12_000, "daily_loss_limit_percent": 2.0,
        "max_drawdown_percent": 8.0, "acknowledge_baseline_reset": True,
    })
    assert allowed.status_code == 200
    assert allowed.json()["policy"]["account_equity_usd"] == 12_000


def test_protection_api_rejects_empty_levels(client):
    response = client.post("/api/risk/protection/set", json={"position_id": "position-123"})
    assert response.status_code == 400
