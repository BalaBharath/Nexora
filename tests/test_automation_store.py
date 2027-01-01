import json
import pytest

from apps.api.app.core import database
from apps.api.app.services import automation_store


def test_controls_default_disabled_and_patch_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "automation.sqlite3")
    automation_store.ensure_automation_schema()
    initial = automation_store.get_control()
    assert initial["config"]["enabled"] is False
    assert initial["config"]["minimum_rule_strength"] == 0.60
    saved = automation_store.update_control({"enabled": True, "risk_percent": 0.20})
    assert saved["config"]["enabled"] is True
    assert saved["config"]["risk_percent"] == 0.20
    try:
        automation_store.update_control({"risk_percent": 9})
        assert False, "Out-of-range risk should be rejected"
    except ValueError:
        pass


def test_candidate_attempts_are_idempotently_reserved(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "automation.sqlite3")
    automation_store.ensure_automation_schema()
    params = {"candidate_key": "same-key", "candidate_id": "candidate-1", "provider_id": "mt5",
              "broker_label": "Demo", "symbol": "EURUSD", "direction": "LONG"}
    first = automation_store.reserve_paper_attempt(**params)
    second = automation_store.reserve_paper_attempt(**params)
    assert first[0] is True
    assert second[0] is False
    assert second[1] == first[1]
    automation_store.finish_paper_attempt(first[1], "REJECTED", reason="test")
    assert automation_store.list_paper_attempts()[0]["status"] == "REJECTED"


def test_control_validation_rejects_integer_fraction_and_unknown_fields():
    with pytest.raises(ValueError):
        automation_store.validate_control_patch({"maximum_open_positions": 2.5})
    with pytest.raises(ValueError):
        automation_store.validate_control_patch({"unexpected_switch": True})


def test_failed_protection_entry_still_counts_toward_daily_automation_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "automation.sqlite3")
    automation_store.ensure_automation_schema()
    inserted, attempt_id = automation_store.reserve_paper_attempt(
        candidate_key="protection-failure", candidate_id="candidate-failure",
        provider_id="mt5", broker_label="Demo", symbol="EURUSD", direction="LONG"
    )
    assert inserted
    automation_store.finish_paper_attempt(attempt_id, "CLOSED_PROTECTION_FAILURE",
                                          position_id="paper-position-1")
    assert automation_store.count_filled_attempts_since("2020-01-01T00:00:00+00:00") == 1
