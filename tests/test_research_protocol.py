import pytest

from apps.api.app.services.research_protocol import (
    assert_single_source_stream,
    build_five_year_validation_plan,
    combine_timeframe_councils,
    normalize_market_event,
    provider_readiness_snapshot,
)


def test_five_year_plan_splits_two_development_years_from_year_three():
    result = build_five_year_validation_plan("2022-01-01", "2026-12-31")
    assert result["development_period"]["start_date_inclusive"] == "2022-01-01"
    assert result["development_period"]["end_date_inclusive"] == "2023-12-31"
    assert result["development_period"]["end_date_exclusive"] == "2024-01-01"
    assert result["out_of_sample_period"]["start_date_inclusive"] == "2024-01-01"
    assert result["out_of_sample_period"]["end_date_inclusive"] == "2026-12-31"
    assert result["partition_rules"]["overlap"] is False
    assert result["partition_rules"]["out_of_sample_tuning_allowed"] is False
    assert result["required_market_scope"]["symbol_timeframe_series_required"] == 49
    assert result["status"] == "PLAN_ONLY_NOT_DATA_VALIDATED"


def test_five_year_plan_rejects_short_history_and_reversed_dates():
    with pytest.raises(ValueError, match="shorter than five"):
        build_five_year_validation_plan("2022-01-01", "2025-12-31")
    with pytest.raises(ValueError, match="on or before"):
        build_five_year_validation_plan("2026-01-01", "2025-12-31")


def test_five_year_plan_handles_leap_day_split():
    result = build_five_year_validation_plan("2020-02-29", "2025-02-28")
    assert result["development_period"]["end_date_inclusive"] == "2022-02-27"
    assert result["out_of_sample_period"]["start_date_inclusive"] == "2022-02-28"


def test_five_year_plan_rejects_policy_drift():
    with pytest.raises(ValueError, match="fixes development_years"):
        build_five_year_validation_plan("2022-01-01", "2026-12-31", development_years=3)


def test_market_event_contract_keeps_availability_timestamps_separate():
    event = normalize_market_event({
        "provider_id": "fixture_provider", "broker_label": "Fixture Broker",
        "symbol": "EUR/USD", "source_symbol": "EURUSD.a",
        "event_ts_ms": 1704067200000, "observed_at": "2024-01-01T00:00:01+05:30",
        "bid": 1.1000, "ask": 1.1002,
    })
    assert event["symbol"] == "EURUSD"
    assert event["broker_label"] == "Fixture Broker"
    assert event["spread"] == pytest.approx(0.0002)
    assert event["mid"] == pytest.approx(1.1001)
    assert event["observed_at_utc"] == "2023-12-31T18:30:01+00:00"
    assert event["source_available_at_utc"] is None
    assert event["public_available_at_utc"] is None


def test_market_event_contract_rejects_timezone_free_availability_and_invalid_quotes():
    base = {
        "provider_id": "fixture_provider", "symbol": "EURUSD",
        "event_ts_ms": 1704067200000, "observed_at": "2024-01-01T00:00:00",
        "bid": 1.1, "ask": 1.1002,
    }
    with pytest.raises(ValueError, match="explicit timezone"):
        normalize_market_event(base)
    base["observed_at"] = "2024-01-01T00:00:00Z"
    base["ask"] = 1.0
    with pytest.raises(ValueError, match="ask >= bid"):
        normalize_market_event(base)


def test_public_information_replay_requires_real_public_available_at():
    event = {
        "provider_id": "fixture_provider", "symbol": "EURUSD",
        "event_ts_ms": 1704067200000, "observed_at": "2024-01-01T00:00:00Z",
        "bid": 1.1, "ask": 1.1002,
        "availability_kind": "PUBLIC_INFORMATION_REPLAY",
    }
    with pytest.raises(ValueError, match="requires verified public_available_at"):
        normalize_market_event(event)


def test_source_stream_guard_refuses_provider_or_broker_blending():
    rows = [
        {"provider_id": "mt5", "broker_label": "Broker A"},
        {"provider_id": "mt5", "broker_label": "Broker A"},
    ]
    assert assert_single_source_stream(rows) == ("mt5", "Broker A")
    with pytest.raises(ValueError, match="different provider/broker"):
        assert_single_source_stream(rows + [{"provider_id": "mt5", "broker_label": "Broker B"}])


def _snapshot(timeframe, evaluations, *, provider="mt5", broker="Broker A", connected=True):
    return {
        "timeframe": timeframe, "active_adapter_connected": connected,
        "source_provider_id": provider if connected else None,
        "source_broker_label": broker if connected else None,
        "evaluations": evaluations,
    }


def _evaluation(symbol="EURUSD", strategy="trend_continuation", direction="LONG", qualified=True, strength=0.8):
    candidate = {"symbol": symbol, "strategy_id": strategy, "direction": direction, "signal_strength": strength}
    return {
        "symbol": symbol, "candidate": candidate,
        "qualified_for_risk_review": qualified, "decision_reason": "fixture council result",
    }


def test_multi_timeframe_confluence_requires_two_frames_including_higher():
    result = combine_timeframe_councils([
        _snapshot("5m", [_evaluation()]),
        _snapshot("1h", [_evaluation(strength=0.9)]),
    ])
    assert result["status"] == "CONFLUENCE_AVAILABLE"
    assert result["confluent_count"] == 1
    assert result["items"][0]["decision"] == "CONFLUENT_FOR_RISK_REVIEW"
    assert result["items"][0]["supporting_timeframes"] == ["5m", "1h"]
    assert result["safety"]["paper_orders_created"] == 0


def test_multi_timeframe_confluence_rejects_two_low_timeframes_only():
    result = combine_timeframe_councils([
        _snapshot("1m", [_evaluation()]),
        _snapshot("5m", [_evaluation()]),
    ])
    assert result["status"] == "NO_TRADE"
    assert result["items"][0]["decision"] == "NO_TRADE"


def test_multi_timeframe_confluence_blocks_different_sources():
    result = combine_timeframe_councils([
        _snapshot("5m", [_evaluation()], broker="Broker A"),
        _snapshot("1h", [_evaluation()], broker="Broker B"),
    ])
    assert result["status"] == "SOURCE_MISMATCH"
    assert result["items"] == []
    assert result["safety"]["broker_orders_sent"] == 0


def test_multi_timeframe_confluence_abstains_without_live_source():
    result = combine_timeframe_councils([
        _snapshot("5m", [], connected=False),
        _snapshot("1h", [], connected=False),
    ])
    assert result["status"] == "NO_ACTIVE_SOURCE"


def test_provider_readiness_does_not_return_secret_values(monkeypatch):
    from apps.api.app.core import config

    monkeypatch.setattr(config, "MT5_LIVE_DATA_ENABLED", False)
    monkeypatch.setattr(config, "MT5_DATA_TERMS_CONFIRMED", False)
    monkeypatch.setattr(config, "MT5_TERMINAL_PATH", "")
    monkeypatch.setattr(config, "DUKASCOPY_S3_ENABLED", False)
    monkeypatch.setattr(config, "DUKASCOPY_DATA_TERMS_CONFIRMED", False)
    monkeypatch.setenv("NEXORA_FRED_API_KEY", "must-never-be-returned")
    result = provider_readiness_snapshot()
    assert "must-never-be-returned" not in str(result)
    assert result["safety"]["network_requests"] == 0
    assert result["safety"]["secrets_returned"] is False
    fred = next(item for item in result["providers"] if item["provider_id"] == "fred_alfred")
    assert fred["configured"] is True
    assert fred["connection_tested"] is False
    assert fred["data_received"] is False
