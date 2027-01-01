def test_feed_health_endpoint_is_read_only_when_disconnected(client, monkeypatch):
    from apps.api.app.services.live_market_data import live_market_service

    monkeypatch.setattr(live_market_service, "_provider", None)
    monkeypatch.setattr(live_market_service, "_connected_at", None)
    monkeypatch.setattr(live_market_service, "_broker_label", "")

    response = client.get("/api/live-market/feed-health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["overall_status"] == "DISCONNECTED"
    assert payload["connected"] is False
    assert len(payload["items"]) == 7
    assert payload["safety"] == {
        "network_requests": 0,
        "database_rows_written": 0,
        "archive_writes": 0,
        "live_trading_enabled": False,
    }
