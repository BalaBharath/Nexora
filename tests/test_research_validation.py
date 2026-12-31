from datetime import date
import math

import pytest

from apps.api.app.services import tick_cost_sensitivity, walk_forward


def _bars(count=1000):
    rows = []
    start_ms = 1705276800000
    for index in range(count):
        mid = 1.10 + 0.0005 * math.sin(index / 23.0) + index * 0.0000001
        spread = 0.00012 + 0.00001 * (1 + math.sin(index / 11.0))
        rows.append({
            "bucket_start_ts_ms": start_ms + index * 60_000,
            "mid_close": mid,
            "bid_open": mid - spread / 2,
            "ask_open": mid + spread / 2,
            "bid_close": mid - spread / 2,
            "ask_close": mid + spread / 2,
            "spread_mean": spread,
            "tick_count": 12,
        })
    return rows


def test_cost_sensitivity_runs_three_explicit_scenarios(monkeypatch):
    calls = []

    def fake_backtest(**kwargs):
        calls.append(kwargs)
        return {
            "trades": 4, "net_return_pct": 1.0 - kwargs["cost_bps_per_side"],
            "max_drawdown_pct": 2.0, "profit_factor": 1.2,
            "average_observed_spread_bps": 1.1, "total_commission": 3.0,
        }

    monkeypatch.setattr(tick_cost_sensitivity, "run_tick_bar_backtest", fake_backtest)
    result = tick_cost_sensitivity.run_tick_cost_sensitivity(
        symbol="EURUSD", timeframe="1m", strategy_id="ema_trend",
        start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
        cost_bps_per_side=0.5, slippage_bps_per_side=0.25,
    )
    assert [item["scenario"] for item in result["scenarios"]] == ["BASELINE", "COST_2X", "COST_3X"]
    assert [call["cost_bps_per_side"] for call in calls] == [0.5, 1.0, 1.5]
    assert all(call["provider_id"] == "dukascopy_s3" for call in calls)


def test_cost_sensitivity_rejects_inputs_that_would_silently_cap_3x(monkeypatch):
    monkeypatch.setattr(tick_cost_sensitivity, "run_tick_bar_backtest", lambda **kwargs: {})
    with pytest.raises(ValueError, match="333.333"):
        tick_cost_sensitivity.run_tick_cost_sensitivity(
            symbol="EURUSD", timeframe="1m", strategy_id="ema_trend",
            start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
            cost_bps_per_side=400.0, slippage_bps_per_side=0.5,
        )


def test_walk_forward_uses_expanding_chronological_windows(monkeypatch, client):
    bars = _bars(1000)
    monkeypatch.setattr(walk_forward, "read_tick_bars", lambda *args, **kwargs: bars)
    result = walk_forward.run_walk_forward_validation(
        symbol="EURUSD", timeframe="1m", strategy_id="ema_trend",
        start_date=date(2024, 1, 1), end_date=date(2024, 1, 3), folds=5,
    )
    assert result["mode"] == "CHRONOLOGICAL_TICK_BAR_WALK_FORWARD"
    assert result["fold_count"] == 5
    assert result["out_of_sample_summary"]["test_windows"] == 5
    assert len(result["dataset_sha256"]) == 64
    for fold in result["folds"]:
        assert fold["train"]["bars"] >= 120
        assert fold["validation"]["bars"] >= 60
        assert fold["out_of_sample"]["bars"] >= 60
        assert fold["out_of_sample"]["positions_carried_into_segment"] is False
    saved = walk_forward.list_walk_forward_runs(10)
    assert any(item["run_id"] == result["run_id"] for item in saved)


def test_walk_forward_rejects_short_history(monkeypatch):
    monkeypatch.setattr(walk_forward, "read_tick_bars", lambda *args, **kwargs: _bars(599))
    with pytest.raises(ValueError, match="At least 600"):
        walk_forward.run_walk_forward_validation(
            symbol="EURUSD", timeframe="1m", strategy_id="ema_trend",
            start_date=date(2024, 1, 1), end_date=date(2024, 1, 2),
        )


def test_walk_forward_api_rejects_unknown_instrument(client):
    response = client.post("/api/research-validation/walk-forward", json={
        "symbol": "XAUUSD", "timeframe": "1h", "strategy_id": "ema_trend",
        "start_date": "2024-01-01", "end_date": "2024-01-03", "folds": 5,
    })
    assert response.status_code == 400
