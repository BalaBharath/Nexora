from datetime import datetime, timedelta, timezone

import pytest

from apps.api.app.services.historical_risk_controls import simulate_historical_symbol_with_risk


def sample_bars(count=100):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    price = 1.0
    for i in range(count):
        # A deterministic gentle trend with realistic OHLC ordering.
        price *= 1.0002
        rows.append({"timestamp": (start + timedelta(hours=i)).isoformat(),
                     "open": price * 0.9999, "high": price * 1.001,
                     "low": price * 0.999, "close": price, "volume": 0})
    return rows


def run(**overrides):
    args = dict(symbol="EURUSD", bars=sample_bars(), starting_capital=10000,
                strategy_id="ema_trend", cost_bps_per_side=2,
                slippage_bps_per_side=1, position_fraction=0.1,
                stop_loss_pct=1.0, take_profit_pct=2.0,
                risk_per_trade_pct=0.5, daily_loss_limit_pct=3.0,
                max_drawdown_limit_pct=10.0)
    args.update(overrides)
    return simulate_historical_symbol_with_risk(**args)


def test_risk_aware_simulation_reports_controls_and_currency_scope():
    result = run()
    assert result["risk_controls_enabled"] is True
    assert result["risk_per_trade_pct"] == 0.5
    assert "abstract simulation-capital units" in result["currency_note"].lower()
    assert result["ending_capital"] > 0


def test_invalid_risk_parameters_rejected():
    with pytest.raises(ValueError):
        run(stop_loss_pct=0)
    with pytest.raises(ValueError):
        run(risk_per_trade_pct=3)


def test_requires_sufficient_bars():
    with pytest.raises(ValueError, match="60 bars"):
        run(bars=sample_bars(59))


def test_stop_wins_when_stop_and_target_are_both_touched_in_same_bar(monkeypatch):
    from apps.api.app.services import historical_risk_controls as controls
    fast = [0.0] * 50 + [2.0] * 50
    slow = [1.0] * 100
    # Creates one LONG crossover on the next bar, then remains positive.
    monkeypatch.setattr(controls, "ema", lambda _values, period: fast if period == 20 else slow)
    monkeypatch.setattr(controls, "rsi_series", lambda values, _period: [None] * len(values))
    bars = sample_bars(100)
    bars[51].update({"open": 1.0, "high": 1.001, "low": 0.999, "close": 1.0})
    bars[52].update({"open": 1.0, "high": 1.05, "low": 0.90, "close": 1.0})
    result = run(bars=bars, stop_loss_pct=1.0, take_profit_pct=2.0)
    assert result["stop_loss_exits"] == 1
    assert result["take_profit_exits"] == 0
    assert result["trades"] == 1


def test_risk_sizing_is_capped_by_existing_allocation_limit(monkeypatch):
    from apps.api.app.services import historical_risk_controls as controls
    fast = [0.0] * 50 + [2.0] * 50
    slow = [1.0] * 100
    monkeypatch.setattr(controls, "ema", lambda _values, period: fast if period == 20 else slow)
    monkeypatch.setattr(controls, "rsi_series", lambda values, _period: [None] * len(values))
    bars = sample_bars(100)
    result = run(bars=bars, position_fraction=0.1, risk_per_trade_pct=2.0, stop_loss_pct=0.1)
    assert result["allocation_cap_applied_count"] >= 1


def test_daily_realized_loss_blocks_later_entries(monkeypatch):
    from apps.api.app.services import historical_risk_controls as controls
    fast = [0.0] * 50 + [2.0, 2.0, 0.0, 0.0, 2.0, 2.0] + [2.0] * 44
    slow = [1.0] * 100
    monkeypatch.setattr(controls, "ema", lambda _values, period: fast if period == 20 else slow)
    monkeypatch.setattr(controls, "rsi_series", lambda values, _period: [None] * len(values))
    bars = sample_bars(100)
    bars[53].update({"open": 0.97, "low": 0.969})  # Gap through stop; OHLC remains valid.
    result = run(bars=bars, stop_loss_pct=1.0, daily_loss_limit_pct=0.1, max_drawdown_limit_pct=None)
    assert result["daily_limit_blocked_entries"] >= 1


def test_realized_drawdown_blocks_later_entries(monkeypatch):
    from apps.api.app.services import historical_risk_controls as controls
    fast = [0.0] * 50 + [2.0, 2.0, 0.0, 0.0, 2.0, 2.0] + [2.0] * 44
    slow = [1.0] * 100
    monkeypatch.setattr(controls, "ema", lambda _values, period: fast if period == 20 else slow)
    monkeypatch.setattr(controls, "rsi_series", lambda values, _period: [None] * len(values))
    bars = sample_bars(100)
    bars[53].update({"open": 0.97, "low": 0.969})
    result = run(bars=bars, daily_loss_limit_pct=None, max_drawdown_limit_pct=0.1)
    assert result["drawdown_limit_blocked_entries"] >= 1


def test_entry_bar_stop_is_checked_without_lookahead(monkeypatch):
    from apps.api.app.services import historical_risk_controls as controls
    fast = [0.0] * 50 + [2.0] * 50
    slow = [1.0] * 100
    monkeypatch.setattr(controls, "ema", lambda _values, period: fast if period == 20 else slow)
    monkeypatch.setattr(controls, "rsi_series", lambda values, _period: [None] * len(values))
    bars = sample_bars(100)
    bars[51].update({"open": 1.0, "high": 1.03, "low": 0.98, "close": 1.0})
    result = run(bars=bars, stop_loss_pct=1.0, take_profit_pct=2.0)
    assert result["stop_loss_exits"] == 1
    assert result["take_profit_exits"] == 0
    assert result["trades"] == 1


def test_non_chronological_bars_are_rejected():
    bars = sample_bars(100)
    bars[70], bars[71] = bars[71], bars[70]
    with pytest.raises(ValueError, match="strictly increasing"):
        run(bars=bars)


def test_invalid_ohlc_order_is_rejected():
    bars = sample_bars(100)
    bars[75]["high"] = bars[75]["low"] - 0.01
    with pytest.raises(ValueError, match="high/low ordering"):
        run(bars=bars)


def test_unsupported_strategy_is_rejected():
    with pytest.raises(ValueError, match="Unsupported historical risk strategy"):
        run(strategy_id="unknown")


def test_non_finite_historical_ohlc_price_is_rejected():
    bars = sample_bars(100)
    bars[80]["close"] = float("nan")
    with pytest.raises(ValueError, match="non-finite or non-positive"):
        run(bars=bars)
