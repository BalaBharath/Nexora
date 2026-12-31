"""Tests for live-data feature, regime and strategy research services."""
from datetime import datetime, timedelta, timezone

import pytest

from apps.api.app.services.live_intelligence import (
    classify_live_regime,
    compute_live_features,
    generate_strategy_candidates,
)


def _bars(count=90, start=1.1000, step=0.0001):
    rows = []
    origin = datetime.now(timezone.utc) - timedelta(minutes=count + 2)
    for index in range(count):
        close = start + step * index
        open_price = close - step * 0.2
        rows.append({
            "bar_open_ms": int((origin + timedelta(minutes=index)).timestamp() * 1000),
            "bar_open_time": (origin + timedelta(minutes=index)).isoformat(),
            "bar_close_time": (origin + timedelta(minutes=index + 1)).isoformat(),
            "open": open_price,
            "high": close + step * 0.25,
            "low": open_price - step * 0.25,
            "close": close,
            "mean_spread": 0.00002,
            "tick_count": 20,
            "provider_id": "mt5_broker_terminal",
            "broker_label": "Test MT5",
        })
    return rows


def test_live_features_are_finite_and_warm_up_before_50_bars():
    short = compute_live_features(_bars(20))
    assert short["status"] == "WARMING_UP"
    assert short["minimum_bars_required"] == 50

    full = compute_live_features(_bars(90))
    assert full["status"] == "READY"
    assert full["bar_count"] == 90
    assert full["ema20"] > full["ema50"]
    assert full["rsi14"] == pytest.approx(100.0)
    assert full["atr14_bps"] > 0
    assert full["mean_spread_bps"] > 0
    assert full["return_20_bps"] > 0


def test_regime_classifier_identifies_persistent_directional_move():
    bars = _bars(90)
    features = compute_live_features(bars)
    regime = classify_live_regime(bars, features)
    assert regime["regime"] == "TRENDING_UP"
    assert 0 <= regime["rule_strength"] <= 1


def test_regime_classifier_abstains_with_insufficient_data():
    bars = _bars(30)
    features = compute_live_features(bars)
    regime = classify_live_regime(bars, features)
    assert regime["regime"] == "INSUFFICIENT_DATA"
    assert regime["rule_strength"] is None


def test_regime_classifier_identifies_low_efficiency_range():
    bars = []
    origin = datetime.now(timezone.utc) - timedelta(minutes=92)
    for index in range(90):
        close = 1.1000 + 0.0001 * [0, 1, 0, -1][index % 4]
        opened = close
        timestamp = origin + timedelta(minutes=index)
        bars.append({
            "bar_open_ms": int(timestamp.timestamp() * 1000),
            "bar_open_time": timestamp.isoformat(),
            "bar_close_time": (timestamp + timedelta(minutes=1)).isoformat(),
            "open": opened, "high": close + 0.00003,
            "low": close - 0.00003, "close": close,
            "mean_spread": 0.00002, "tick_count": 20,
        })
    features = compute_live_features(bars)
    regime = classify_live_regime(bars, features)
    assert regime["regime"] == "RANGING"
    assert regime["rule_strength"] == pytest.approx(1.0)


def test_strategy_candidates_are_research_only_and_not_execution_instructions():
    bars = _bars(90)
    features = compute_live_features(bars)
    regime = classify_live_regime(bars, features)
    candidates = generate_strategy_candidates("EURUSD", "1m", bars, features, regime)
    trend = next(item for item in candidates if item["strategy_id"] == "trend_continuation")
    assert trend["direction"] == "LONG"
    assert trend["status"] == "RESEARCH_ONLY"
    assert trend["execution"] == "NOT_CONNECTED_TO_PAPER_ORDERS"


def test_breakout_reference_excludes_current_completed_bar():
    bars = _bars(60, start=1.1000, step=0.0)
    prior_high = max(row["high"] for row in bars[-21:-1])
    bars[-1]["close"] = prior_high + 0.0005
    bars[-1]["high"] = prior_high + 0.0006
    features = compute_live_features(bars)
    # Supply a valid, ready regime for isolating the breakout rule itself.
    features["status"] = "READY"
    candidates = generate_strategy_candidates(
        "EURUSD", "1m", bars, features,
        {"regime": "TRANSITIONAL", "rule_strength": 0.4},
    )
    breakout = next(item for item in candidates if item["strategy_id"] == "range_breakout")
    assert breakout["direction"] == "LONG"
    assert "prior 20-bar high" in breakout["reason"]


def test_live_readiness_and_snapshot_routes_report_actual_disconnected_state(client, monkeypatch):
    from apps.api.app.services.live_market_data import live_market_service

    monkeypatch.setattr(live_market_service, "_provider", None)
    monkeypatch.setattr(live_market_service, "_connected_at", None)
    monkeypatch.setattr(live_market_service, "_broker_label", "")

    readiness = client.get("/api/live-market/paper/readiness?symbol=EURUSD")
    assert readiness.status_code == 200
    assert readiness.json()["adapter_connected"] is False
    assert readiness.json()["can_open_paper_fill"] is False

    blocked_entry = client.post("/api/live-market/paper/orders", json={
        "symbol": "EURUSD", "side": "LONG", "quantity_units": 1000,
        "slippage_bps": 0, "commission_bps_per_side": 0,
        "idempotency_key": "disconnect-entry-test",
    })
    assert blocked_entry.status_code == 400
    assert "adapter is disconnected" in blocked_entry.json()["detail"]

    snapshot = client.get("/api/live-market/intelligence/snapshot?timeframe=1m")
    assert snapshot.status_code == 200
    payload = snapshot.json()
    assert len(payload["items"]) == 7
    assert payload["active_adapter_connected"] is False
    assert payload["candidate_count"] == 0
    assert payload["live_trading_enabled"] is False
