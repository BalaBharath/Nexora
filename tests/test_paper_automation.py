from apps.api.app.services.paper_automation import paper_automation_worker


def test_worker_is_stopped_by_default():
    status = paper_automation_worker.status()
    assert status["running"] is False
    assert status["state"] == "STOPPED"
    assert status["worker_scope"] == "LIVE_PAPER_ONLY"
    assert status["auto_start"] is False
    assert status["live_trading_enabled"] is False


def test_worker_does_not_run_a_cycle_when_global_policy_is_disabled(monkeypatch):
    from apps.api.app.services import paper_automation

    monkeypatch.setattr(paper_automation, "get_control", lambda: {"config": {"enabled": False}})
    monkeypatch.setattr(paper_automation, "build_council_snapshot", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("council must not run")))
    result = paper_automation.paper_automation_worker.run_cycle()
    assert result["status"] == "DISABLED"
    assert result["filled"] == 0


def test_protection_monitor_must_match_saved_cost_and_interval_controls():
    from apps.api.app.services.paper_automation import PaperAutomationWorker

    controls = {"protection_poll_interval_seconds": 2, "slippage_bps": 1.0, "commission_bps_per_side": 1.0}
    matching = {"interval_seconds": 2, "slippage_bps": 1.0, "commission_bps_per_side": 1.0}
    mismatching = {"interval_seconds": 5, "slippage_bps": 1.0, "commission_bps_per_side": 1.0}
    assert PaperAutomationWorker._monitor_matches_controls(matching, controls) is True
    assert PaperAutomationWorker._monitor_matches_controls(mismatching, controls) is False


def test_monitor_settings_match_requires_exact_worker_cost_model():
    from apps.api.app.services.paper_automation import PaperAutomationWorker

    controls = {"protection_poll_interval_seconds": 2, "slippage_bps": 1.0, "commission_bps_per_side": 1.0}
    monitor = {"interval_seconds": 2, "slippage_bps": 1.0, "commission_bps_per_side": 1.0}
    assert PaperAutomationWorker._monitor_matches_controls(monitor, controls)
    monitor["commission_bps_per_side"] = 2.0
    assert not PaperAutomationWorker._monitor_matches_controls(monitor, controls)


def test_worker_status_exposes_armed_source_only_when_set():
    from apps.api.app.services.paper_automation import PaperAutomationWorker

    worker = PaperAutomationWorker()
    assert worker.status()["armed_source"] is None
    worker._armed_source = ("mt5-test", "Demo Broker")
    assert worker.status()["armed_source"] == {"provider_id": "mt5-test", "broker_label": "Demo Broker"}
