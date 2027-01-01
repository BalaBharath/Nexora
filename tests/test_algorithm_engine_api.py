from datetime import datetime, timedelta, timezone

def _bars(count=60):
    start = datetime(2027, 1, 1, tzinfo=timezone.utc)
    rows = []
    price = 1.2
    for index in range(count):
        price -= 0.001
        stamp = (start + timedelta(minutes=index)).isoformat()
        rows.append({"bar_id": f"fixture-{index}", "timestamp": stamp, "available_at": stamp,
                     "open": price + 0.0002, "high": price + 0.0003,
                     "low": price - 0.0003, "close": price, "quality": "VALID"})
    return rows

def test_algorithm_engine_endpoints_and_decision_contract(client):
    catalog = client.get("/api/algorithm-engine/strategies")
    assert catalog.status_code == 200
    assert catalog.json()["engine_version"] == "5.2.0"
    response = client.post("/api/algorithm-engine/evaluate", json={
        "strategy_id": "rsi_reversion", "symbol": "EURUSD", "timeframe": "1m",
        "decision_time": "2027-01-02T00:00:00Z", "bars": _bars(),
        "cost_model": {"spread_bps": 1, "commission_bps_per_side": 2, "slippage_bps_per_side": 0.5},
    })
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["decision"] == "LONG"
    assert result["strategy_version"] == "rsi_reversion@1.0.0"
    assert result["configuration_sha256"]
    assert result["bar_snapshot_sha256"]
    assert result["execution"] == "NOT_SUBMITTED"
    assert result["live_trading_enabled"] is False
