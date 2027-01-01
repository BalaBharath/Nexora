import math

import pytest

from apps.api.app.services.historical_trade_replay import simulate_symbol_replay


def _bars(count=180):
    rows = []
    previous = 1.10
    for index in range(count):
        # Alternating regimes create EMA crosses without future information.
        drift = 0.00012 if (index // 30) % 2 == 0 else -0.00012
        close = previous + drift + (0.00035 if index % 7 == 0 else -0.00008)
        open_price = previous
        rows.append({"timestamp": f"2026-01-{1 + index // 1440:02d}T{(index // 60) % 24:02d}:{index % 60:02d}:00+00:00",
                     "open": open_price, "high": max(open_price, close) + 0.0002,
                     "low": min(open_price, close) - 0.0002, "close": close})
        previous = close
    return rows


def test_replay_produces_per_trade_records_and_equity_curve():
    result = simulate_symbol_replay(symbol="EURUSD", bars=_bars(), strategy_id="ema_trend",
                                    initial_capital=10000, position_fraction=0.1,
                                    cost_bps_per_side=1, slippage_bps_per_side=0.5,
                                    stop_loss_pct=0.5, take_profit_pct=1.0)
    summary = result["summary"]
    assert summary["bars_used"] == 180
    assert summary["equity_curve"][0]["equity"] == 10000
    assert summary["trade_count"] == len(result["trades"])
    assert all(math.isfinite(row["net_pnl_quote_units"]) for row in result["trades"])
    assert all(row["entry_time"] >= row["signal_time"] for row in result["trades"])


def test_replay_rejects_insufficient_bars():
    with pytest.raises(ValueError, match="at least 60"):
        simulate_symbol_replay(symbol="EURUSD", bars=_bars(59), strategy_id="ema_trend",
                               initial_capital=10000, position_fraction=0.1,
                               cost_bps_per_side=1, slippage_bps_per_side=1,
                               stop_loss_pct=1, take_profit_pct=2)


def test_same_candle_stop_has_priority_over_target():
    from apps.api.app.services.historical_trade_replay import protective_exit_from_ohlc
    hit = protective_exit_from_ohlc("LONG", open_price=1.1000, high=1.1200, low=1.0800,
                                    stop_loss=1.0900, take_profit=1.1100)
    assert hit == (1.09, "STOP_LOSS")


def test_local_archive_coverage_inspection_never_downloads_and_reports_readiness(monkeypatch):
    from apps.api.app.services import historical_trade_replay as replay

    monkeypatch.setattr(replay, "get_bars", lambda symbol, timeframe, limit=1000: _bars(65))
    report = replay.inspect_local_historical_coverage(
        symbols=["EURUSD"], timeframe="1m", start_date="2026-01-01", end_date="2026-01-03"
    )
    assert report["download_performed"] is False
    assert report["all_pairs_ready"] is True
    assert report["pairs"][0]["valid_bar_count"] == 65


def test_local_archive_coverage_inspection_flags_insufficient_history(monkeypatch):
    from apps.api.app.services import historical_trade_replay as replay

    monkeypatch.setattr(replay, "get_bars", lambda symbol, timeframe, limit=1000: _bars(20))
    report = replay.inspect_local_historical_coverage(
        symbols=["EURUSD"], timeframe="1m", start_date="2026-01-01", end_date="2026-01-03"
    )
    assert report["all_pairs_ready"] is False
    assert report["pairs"][0]["status"] == "INSUFFICIENT_LOCAL_HISTORY"

def test_synthetic_and_invalid_quality_rows_are_not_accepted_as_history(monkeypatch):
    from apps.api.app.services import historical_trade_replay as replay

    rows = _bars(65)
    for row in rows:
        row["quality"] = "SYNTHETIC"
    monkeypatch.setattr(replay, "get_bars", lambda symbol, timeframe, limit=1000: rows)
    report = replay.inspect_local_historical_coverage(
        symbols=["EURUSD"], timeframe="1m", start_date="2026-01-01", end_date="2026-01-03"
    )
    assert report["pairs"][0]["valid_bar_count"] == 0
    assert report["all_pairs_ready"] is False

