import pytest

from apps.api.app.services.live_microstructure import calculate_quote_microstructure


def test_quote_microstructure_measures_quote_updates_not_trade_flow():
    rows = [
        {"event_ts_ms": 1000, "bid": 1.10000, "ask": 1.10002, "quality_status": "VALID"},
        {"event_ts_ms": 2000, "bid": 1.10010, "ask": 1.10012, "quality_status": "VALID"},
        {"event_ts_ms": 3000, "bid": 1.10005, "ask": 1.10007, "quality_status": "VALID"},
        {"event_ts_ms": 4000, "bid": 1.10005, "ask": 1.10007, "quality_status": "VALID"},
        {"event_ts_ms": 5000, "bid": 1.0, "ask": 0.9, "quality_status": "CROSSED_QUOTE"},
    ]
    result = calculate_quote_microstructure(rows, now_ms=6000, window_seconds=60)

    assert result["state"] == "READY"
    assert result["valid_tick_count"] == 4
    assert result["invalid_tick_count"] == 1
    assert result["uptick_count"] == 1
    assert result["downtick_count"] == 1
    assert result["unchanged_count"] == 1
    assert result["directional_quote_imbalance"] == pytest.approx(0.0)
    assert result["current_spread_bps"] > 0
    assert result["net_change_bps"] > 0


def test_quote_microstructure_abstains_without_valid_quotes():
    result = calculate_quote_microstructure(
        [{"event_ts_ms": 1000, "bid": None, "ask": None, "quality_status": "UNAVAILABLE"}],
        now_ms=2000,
        window_seconds=60,
    )
    assert result["state"] == "NO_VALID_QUOTES"
    assert result["valid_tick_count"] == 0
    assert result["invalid_tick_count"] == 1



def test_quote_microstructure_flags_future_dated_rows():
    result = calculate_quote_microstructure(
        [{"event_ts_ms": 20_000, "bid": 1.1, "ask": 1.10002, "quality_status": "VALID"}],
        now_ms=1_000,
        window_seconds=60,
    )
    assert result["state"] == "FUTURE_TIMESTAMP"
    assert result["valid_tick_count"] == 0
    assert result["future_tick_count"] == 1
