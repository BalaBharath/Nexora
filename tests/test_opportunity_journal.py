import pytest

from apps.api.app.services.opportunity_journal import (
    candidates_to_invalidate,
    make_event_key,
    should_record_data_state,
)


def test_event_key_is_stable_and_source_scoped():
    first = make_event_key("CANDIDATE_DETECTED", "provider-a", "Broker A", "EURUSD:1m:candidate")
    repeated = make_event_key("CANDIDATE_DETECTED", "provider-a", "Broker A", "EURUSD:1m:candidate")
    other_source = make_event_key("CANDIDATE_DETECTED", "provider-b", "Broker A", "EURUSD:1m:candidate")
    assert first == repeated
    assert first != other_source


def test_data_state_is_logged_only_on_transition():
    assert should_record_data_state(None, "READY")
    assert should_record_data_state("READY", "STALE_BARS")
    assert not should_record_data_state("READY", "READY")


def test_candidate_is_invalidated_only_when_pair_is_ready_and_missing():
    active = [
        {"candidate_id": "EURUSD-old", "symbol": "EURUSD"},
        {"candidate_id": "GBPUSD-old", "symbol": "GBPUSD"},
        {"candidate_id": "USDJPY-old", "symbol": "USDJPY"},
    ]
    result = candidates_to_invalidate(
        active,
        current_candidate_ids={"GBPUSD-old"},
        ready_symbols={"EURUSD", "GBPUSD"},
    )
    assert [row["candidate_id"] for row in result] == ["EURUSD-old"]


def test_capture_deduplicates_and_preserves_candidates_during_stale_data(monkeypatch):
    import sqlite3
    from contextlib import contextmanager

    from apps.api.app.services import opportunity_journal as journal

    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row

    @contextmanager
    def test_session():
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    monkeypatch.setattr(journal, "db_session", test_session)
    candidate_a = {
        "candidate_id": "EURUSD:1m:trend:10:00", "symbol": "EURUSD", "timeframe": "1m",
        "strategy_id": "trend_continuation", "direction": "LONG", "signal_strength": 0.82,
        "rank": 1, "regime": "TRENDING_UP", "bar_close_time": "2027-01-01T10:00:00+00:00",
        "reason": "Trend and momentum agree.",
    }
    candidate_b = {**candidate_a, "candidate_id": "EURUSD:1m:trend:10:01",
                   "bar_close_time": "2027-01-01T10:01:00+00:00"}
    state = {"value": {
        "active_adapter_connected": True, "source_provider_id": "provider-1",
        "source_broker_label": "Demo Broker", "items": [{
            "symbol": "EURUSD", "data_state": "READY", "block_reason": None,
            "features": {"last_bar_close_time": "2027-01-01T10:00:00+00:00"},
            "regime": {"regime": "TRENDING_UP"}, "last_quote": {"bid": 1.1, "ask": 1.1001},
            "last_bar_age_seconds": 5, "candidates": [candidate_a],
        }],
    }}
    monkeypatch.setattr(journal.live_intelligence_service, "snapshot", lambda timeframe="1m": state["value"])

    first = journal.capture_opportunity_snapshot()
    repeated = journal.capture_opportunity_snapshot()
    assert first["events_written"] == 2  # initial READY transition + candidate detection
    assert repeated["events_written"] == 0

    state["value"]["items"][0]["candidates"] = []
    disappeared = journal.capture_opportunity_snapshot()
    assert disappeared["candidates_no_longer_qualified"] == 1

    state["value"]["items"][0]["candidates"] = [candidate_b]
    journal.capture_opportunity_snapshot()
    state["value"]["items"][0]["data_state"] = "STALE_BARS"
    state["value"]["items"][0]["candidates"] = []
    stale = journal.capture_opportunity_snapshot()
    assert stale["candidates_no_longer_qualified"] == 0

    state["value"]["active_adapter_connected"] = False
    state["value"]["items"][0]["data_state"] = "LIVE_FEED_NOT_READY"
    disconnected = journal.capture_opportunity_snapshot()
    assert disconnected["recorded"] is True
    assert disconnected["events_written"] == 1  # disconnected data-state transition
    assert disconnected["candidates_no_longer_qualified"] == 0

    state["value"]["active_adapter_connected"] = True
    state["value"]["items"][0]["data_state"] = "READY"
    restored = journal.capture_opportunity_snapshot()
    assert restored["candidates_no_longer_qualified"] == 1

    history = journal.list_opportunity_events(limit=50)
    assert any(item["event_type"] == "CANDIDATE_DETECTED" and item["candidate_id"] == candidate_a["candidate_id"] for item in history["items"])
    assert any(item["event_type"] == "CANDIDATE_NO_LONGER_QUALIFIED" and item["candidate_id"] == candidate_b["candidate_id"] for item in history["items"])

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("UPDATE live_opportunity_journal SET reason='tampered'")
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("DELETE FROM live_opportunity_journal")
    connection.close()
