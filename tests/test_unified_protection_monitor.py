from apps.api.app.services import paper_protection_monitor as monitor


def test_batch_monitor_checks_and_closes_unified_protected_live_paper_position(monkeypatch):
    item = {
        "position_id": "unified-position-1",
        "symbol": "EURUSD",
        "side": "LONG",
        "provider_id": "mt5",
        "broker_label": "demo",
        "stop_loss_price": 1.095,
        "take_profit_price": 1.12,
        "protection_status": "PROTECTED",
    }
    monkeypatch.setattr(monitor, "list_protections", lambda: {"items": []})
    monkeypatch.setattr(monitor, "_list_unified_protections", lambda: [item])
    monkeypatch.setattr(monitor, "_current_source", lambda: ("mt5", "demo"))
    monkeypatch.setattr(monitor, "_quote", lambda *_args: {
        "bid": 1.094, "ask": 1.0942, "tick_id": "protect-tick", "age_seconds": 0.2,
        "event_time": "2027-01-02T00:00:00+00:00",
    })
    monkeypatch.setattr(monitor, "_close_unified_paper_position", lambda **kwargs: {
        "position": {"position_id": kwargs["position_id"], "status": "CLOSED"},
        "order": {"order_id": "exit-order-1"},
        "fill": {"fill_id": "exit-fill-1"},
        "simulated_only": True,
        "live_trading_enabled": False,
    })
    protection_events = []
    monkeypatch.setattr(monitor, "_record_unified_protection_event", lambda **kwargs: protection_events.append(kwargs))

    result = monitor.check_all_protections(slippage_bps=1, commission_bps_per_side=0.5)
    assert result["status"] == "COMPLETE"
    assert result["protected_position_count"] == 1
    assert result["checked_count"] == 1
    assert result["triggered_count"] == 1
    assert result["results"][0]["ledger"] == "UNIFIED_PAPER_ENGINE"
    assert result["live_trading_enabled"] is False
    assert protection_events[0]["event_type"] == "PROTECTION_STOP_LOSS"
    assert protection_events[0]["order_id"] == "exit-order-1"


def test_unified_protection_quote_failure_is_reported_without_silent_skip(monkeypatch):
    item = {
        "position_id": "unified-position-2", "symbol": "GBPUSD", "side": "SHORT",
        "provider_id": "mt5", "broker_label": "demo",
        "stop_loss_price": 1.30, "take_profit_price": 1.20,
    }
    monkeypatch.setattr(monitor, "list_protections", lambda: {"items": []})
    monkeypatch.setattr(monitor, "_list_unified_protections", lambda: [item])
    monkeypatch.setattr(monitor, "_current_source", lambda: ("mt5", "demo"))
    def fail_quote(*_args):
        raise ValueError("stale quote")
    monkeypatch.setattr(monitor, "_quote", fail_quote)

    result = monitor.check_all_protections(slippage_bps=0, commission_bps_per_side=0)
    assert result["status"] == "PARTIAL"
    assert result["error_count"] == 1
    assert "stale quote" in result["results"][0]["error"]
