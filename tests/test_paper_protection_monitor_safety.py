import threading

from apps.api.app.services import paper_protection_monitor as monitor


def test_worker_pauses_after_per_position_sweep_error(monkeypatch):
    service = monitor.PaperProtectionMonitor()
    monkeypatch.setattr(monitor, "_current_source", lambda: ("mt5", "Demo"))
    monkeypatch.setattr(monitor, "check_all_protections", lambda **_kwargs: {
        "protected_position_count": 1, "checked_count": 0, "triggered_count": 0,
        "error_count": 1, "results": [{"error": "stale quote"}],
        "checked_at": "2027-01-01T00:00:00+00:00",
    })

    service._run(threading.Event())

    status = service.status()
    assert status["running"] is False
    assert status["state"] == "PAUSED_ERROR"
    assert "stale quote" in status["last_error"]


def test_worker_pauses_after_unexpected_exception(monkeypatch):
    service = monitor.PaperProtectionMonitor()
    monkeypatch.setattr(monitor, "_current_source", lambda: ("mt5", "Demo"))

    def fail(**_kwargs):
        raise RuntimeError("sqlite unavailable")

    monkeypatch.setattr(monitor, "check_all_protections", fail)
    service._run(threading.Event())

    status = service.status()
    assert status["running"] is False
    assert status["state"] == "PAUSED_ERROR"
    assert "sqlite unavailable" in status["last_error"]


def test_stop_cleanup_preserves_paused_error_state():
    service = monitor.PaperProtectionMonitor()
    service._state = "PAUSED_ERROR"
    result = service.stop()
    assert result["state"] == "PAUSED_ERROR"
    assert result["running"] is False
