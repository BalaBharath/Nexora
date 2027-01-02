import pytest

from apps.api.app.services import paper_protection_monitor as monitor


@pytest.fixture(autouse=True)
def isolate_unified_protection_ledger(monkeypatch):
    # Service-unit tests must not read or mutate the operator's local .data database.
    monkeypatch.setattr(monitor, "_list_unified_protections", lambda: [])


def test_batch_sweep_checks_only_active_protections(monkeypatch):
    monkeypatch.setattr(monitor, "list_protections", lambda: {"items": [
        {"position_id": "position-active", "symbol": "EURUSD", "protection_status": "ACTIVE"},
        {"position_id": "position-unset", "symbol": "GBPUSD", "protection_status": None},
        {"position_id": "position-done", "symbol": "USDJPY", "protection_status": "TRIGGERED"},
    ]})
    calls = []
    monkeypatch.setattr(monitor, "check_and_execute_protection", lambda **kwargs: (
        calls.append(kwargs) or {"triggered": True, "reason": "STOP_LOSS", "live_trading_enabled": False}
    ))
    result = monitor.check_all_protections(slippage_bps=1, commission_bps_per_side=0.5)
    assert result["protected_position_count"] == 1
    assert result["checked_count"] == 1
    assert result["triggered_count"] == 1
    assert calls[0]["position_id"] == "position-active"
    assert result["live_trading_enabled"] is False


def test_batch_sweep_isolates_per_position_error(monkeypatch):
    monkeypatch.setattr(monitor, "list_protections", lambda: {"items": [
        {"position_id": "position-1", "symbol": "EURUSD", "protection_status": "ACTIVE"},
        {"position_id": "position-2", "symbol": "GBPUSD", "protection_status": "ACTIVE"},
    ]})
    def check(**kwargs):
        if kwargs["position_id"] == "position-1":
            raise ValueError("stale quote")
        return {"triggered": False, "live_trading_enabled": False}
    monkeypatch.setattr(monitor, "check_and_execute_protection", check)
    result = monitor.check_all_protections(slippage_bps=0, commission_bps_per_side=0)
    assert result["status"] == "PARTIAL"
    assert result["error_count"] == 1
    assert result["checked_count"] == 1


def test_batch_sweep_rejects_nonfinite_costs():
    with pytest.raises(ValueError, match="finite"):
        monitor.check_all_protections(slippage_bps=float("nan"), commission_bps_per_side=0)


def test_monitor_requires_source_and_active_protection(monkeypatch):
    service = monitor.PaperProtectionMonitor()
    monkeypatch.setattr(monitor, "_current_source", lambda: None)
    with pytest.raises(ValueError, match="Connect MT5"):
        service.start(slippage_bps=0, commission_bps_per_side=0)
    monkeypatch.setattr(monitor, "_current_source", lambda: ("mt5", "Demo"))
    monkeypatch.setattr(monitor, "list_protections", lambda: {"items": []})
    with pytest.raises(ValueError, match="ACTIVE"):
        service.start(slippage_bps=0, commission_bps_per_side=0)


def test_monitor_status_is_stopped_by_default():
    status = monitor.PaperProtectionMonitor().status()
    assert status["running"] is False
    assert status["state"] == "STOPPED"
    assert status["auto_start"] is False
    assert status["live_trading_enabled"] is False


def test_monitor_interval_and_cost_bounds():
    import pytest
    service = monitor.PaperProtectionMonitor()
    with pytest.raises(ValueError, match="interval_seconds"):
        service.start(interval_seconds=0, slippage_bps=0, commission_bps_per_side=0)
    with pytest.raises(ValueError, match="slippage_bps"):
        service.start(interval_seconds=5, slippage_bps=1001, commission_bps_per_side=0)


def test_monitor_exits_when_no_active_protected_positions_remain(monkeypatch):
    import time

    service = monitor.PaperProtectionMonitor()
    monkeypatch.setattr(monitor, "_current_source", lambda: ("mt5", "Demo"))
    monkeypatch.setattr(monitor, "list_protections", lambda: {"items": [
        {"position_id": "position-1", "symbol": "EURUSD",
         "broker_label": "Demo", "protection_status": "ACTIVE"},
    ]})
    monkeypatch.setattr(monitor, "check_all_protections", lambda **_kwargs: {
        "protected_position_count": 0, "checked_count": 0, "triggered_count": 0,
        "error_count": 0, "results": [], "checked_at": "2027-01-01T00:00:00+00:00",
    })
    service.start(interval_seconds=5, slippage_bps=0, commission_bps_per_side=0)
    deadline = time.monotonic() + 2
    while service.status()["running"] and time.monotonic() < deadline:
        time.sleep(0.01)
    state = service.status()
    assert state["running"] is False
    assert state["run_count"] == 1
