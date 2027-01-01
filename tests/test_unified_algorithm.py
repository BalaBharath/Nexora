from datetime import datetime, timedelta, timezone
import pytest
from apps.api.app.services.unified_algorithm import evaluate_strategy, list_strategy_definitions

def _bars(count=60):
    start = datetime(2027, 1, 1, tzinfo=timezone.utc)
    result = []
    price = 1.2
    for index in range(count):
        price -= 0.001
        stamp = start + timedelta(minutes=index)
        result.append({
            "bar_id": f"fixture-{index}", "timestamp": stamp.isoformat(),
            "available_at": stamp.isoformat(), "open": price + 0.0002,
            "high": price + 0.0003, "low": price - 0.0003, "close": price,
            "quality": "VALID", "source": "controlled-fixture",
        })
    return result

def test_strategy_catalogue_is_explicitly_research_only():
    response = list_strategy_definitions()
    assert response["engine_version"] == "5.2.0"
    assert {item["strategy_id"] for item in response["strategies"]} == {"ema_trend", "rsi_reversion"}
    assert all(item["status"] == "RESEARCH_ONLY" for item in response["strategies"])
    assert response["safety"]["live_trading_enabled"] is False

def test_rsi_baseline_emits_deterministic_long_with_provenance():
    bars = _bars()
    cutoff = (datetime.fromisoformat(bars[-1]["timestamp"]) + timedelta(minutes=1)).isoformat()
    args = dict(strategy_id="rsi_reversion", symbol="EURUSD", timeframe="1m", bars=bars,
                decision_time=cutoff, cost_model={"spread_bps": 1.2,
                "commission_bps_per_side": 2, "slippage_bps_per_side": 0.5})
    first = evaluate_strategy(**args)
    second = evaluate_strategy(**args)
    assert first["decision"] == "LONG"
    assert first["reason"]
    assert first["decision_id"] == second["decision_id"]
    assert first["configuration_sha256"] == second["configuration_sha256"]
    assert first["bar_snapshot_sha256"] == second["bar_snapshot_sha256"]
    assert first["cost_model"]["estimated_round_trip_cost_bps"] == 6.2
    assert first["execution"] == "NOT_SUBMITTED"
    assert first["live_trading_enabled"] is False

def test_algorithm_engine_rejects_future_bar_or_future_availability():
    bars = _bars()
    cutoff = bars[-1]["timestamp"]
    bars[-1]["available_at"] = (datetime.fromisoformat(cutoff) + timedelta(seconds=1)).isoformat()
    with pytest.raises(ValueError, match="Future-data leakage"):
        evaluate_strategy(strategy_id="rsi_reversion", symbol="EURUSD", timeframe="1m",
                          bars=bars, decision_time=cutoff)

def test_algorithm_engine_rejects_naive_decision_timestamp():
    with pytest.raises(ValueError, match="explicit timezone"):
        evaluate_strategy(strategy_id="rsi_reversion", symbol="EURUSD", timeframe="1m",
                          bars=_bars(), decision_time="2027-01-01T02:00:00")

def test_algorithm_engine_rejects_unknown_market_and_invalid_ohlc():
    bars = _bars()
    with pytest.raises(ValueError, match="Unknown active Forex"):
        evaluate_strategy(strategy_id="rsi_reversion", symbol="XAUUSD", timeframe="1m",
                          bars=bars, decision_time="2027-01-02T00:00:00Z")
    broken = _bars()
    broken[0]["high"] = 0.1
    with pytest.raises(ValueError, match="invalid high"):
        evaluate_strategy(strategy_id="rsi_reversion", symbol="EURUSD", timeframe="1m",
                          bars=broken, decision_time="2027-01-02T00:00:00Z")
