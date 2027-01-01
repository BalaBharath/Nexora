"""Deterministic OHLC historical-paper simulation with explicit risk controls.

Uses only stored bars supplied by the historical-paper service. It models one
position per symbol, stop/target checks and realized daily/drawdown entry stops.
It does not model intrabar path, quote conversion, contract specs or broker margin.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from .features import ema, rsi_series


def _finite(name: str, value: float, low: float, high: float) -> float:
    parsed = float(value)
    if not math.isfinite(parsed) or not low <= parsed <= high:
        raise ValueError(f"{name} must be between {low:g} and {high:g}")
    return parsed


def _bar_day(value: Any) -> str:
    raw = str(value or "")
    if not raw:
        return "UNKNOWN"
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).date().isoformat()


def simulate_historical_symbol_with_risk(*, symbol: str, bars: list[dict[str, Any]],
                                         starting_capital: float, strategy_id: str,
                                         cost_bps_per_side: float, slippage_bps_per_side: float,
                                         position_fraction: float, stop_loss_pct: float,
                                         take_profit_pct: float | None, risk_per_trade_pct: float,
                                         daily_loss_limit_pct: float | None,
                                         max_drawdown_limit_pct: float | None) -> dict[str, Any]:
    """Simulate protective exits and risk-based notional sizing on chronological OHLC bars."""
    if len(bars) < 60:
        raise ValueError("At least 60 bars are required")
    if strategy_id not in ("ema_trend", "rsi_reversion"):
        raise ValueError("Unsupported historical risk strategy")
    capital0 = _finite("starting_capital", starting_capital, 1e-9, 1e15)
    fraction = _finite("position_fraction", position_fraction, 1e-9, 0.5)
    stop_pct = _finite("stop_loss_pct", stop_loss_pct, 0.01, 20.0)
    risk_pct = _finite("risk_per_trade_pct", risk_per_trade_pct, 0.01, 2.0)
    target_pct = _finite("take_profit_pct", take_profit_pct, 0.01, 100.0) if take_profit_pct is not None else None
    daily_limit = _finite("daily_loss_limit_pct", daily_loss_limit_pct, 0.01, 50.0) if daily_loss_limit_pct is not None else None
    drawdown_limit = _finite("max_drawdown_limit_pct", max_drawdown_limit_pct, 0.01, 90.0) if max_drawdown_limit_pct is not None else None
    costs_bps = _finite("cost_bps_per_side", cost_bps_per_side, 0.0, 1000.0)
    slippage_bps = _finite("slippage_bps_per_side", slippage_bps_per_side, 0.0, 1000.0)

    # Reject malformed or unordered source bars rather than silently producing
    # a risk report from impossible OHLC values or non-chronological input.
    previous_timestamp: datetime | None = None
    closes: list[float] = []
    for index, row in enumerate(bars):
        try:
            timestamp = datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            timestamp = timestamp.astimezone(timezone.utc)
            values = [float(row[key]) for key in ("open", "high", "low", "close")]
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Historical OHLC row {index} is incomplete or invalid") from exc
        if previous_timestamp is not None and timestamp <= previous_timestamp:
            raise ValueError("Historical OHLC bars must have strictly increasing timestamps")
        previous_timestamp = timestamp
        if not all(math.isfinite(value) and value > 0 for value in values):
            raise ValueError(f"Historical OHLC row {index} contains a non-finite or non-positive price")
        open_price, high_price, low_price, close_price = values
        if high_price < max(open_price, close_price, low_price) or low_price > min(open_price, close_price, high_price):
            raise ValueError(f"Historical OHLC row {index} violates candle high/low ordering")
        closes.append(close_price)
    fast, slow, rsi_values = ema(closes, 20), ema(closes, 50), rsi_series(closes, 14)
    capital = capital0
    peak = capital0
    max_drawdown = 0.0
    side = 0
    entry = 0.0
    notional = 0.0
    stop_price = 0.0
    target_price: float | None = None
    gross_profit = gross_loss = total_costs = 0.0
    wins = losses = trades = 0
    stop_exits = target_exits = daily_blocked = drawdown_blocked = size_cap_hits = 0
    daily_key: str | None = None
    daily_start_equity = capital
    daily_realized = 0.0
    round_trip_rate = 2.0 * (costs_bps + slippage_bps) / 10000.0

    def signal_at(index: int) -> int:
        previous = index - 1
        if strategy_id == "ema_trend":
            if fast[previous] > slow[previous] and fast[previous - 1] <= slow[previous - 1]:
                return 1
            if fast[previous] < slow[previous] and fast[previous - 1] >= slow[previous - 1]:
                return -1
            return 0
        value = rsi_values[previous]
        if value is not None and value < 25:
            return 1
        if value is not None and value > 75:
            return -1
        return 0

    def close_at(exit_price: float, reason: str) -> None:
        nonlocal capital, side, entry, notional, stop_price, target_price
        nonlocal gross_profit, gross_loss, total_costs, wins, losses, trades
        nonlocal daily_realized, stop_exits, target_exits, peak, max_drawdown
        if side == 0:
            return
        gross = notional * ((exit_price / entry) - 1.0) * side
        costs = notional * round_trip_rate
        net = gross - costs
        if gross > 0:
            gross_profit += gross
        elif gross < 0:
            gross_loss += abs(gross)
        total_costs += costs
        capital += net
        daily_realized += net
        trades += 1
        wins += int(net > 0)
        losses += int(net < 0)
        stop_exits += int(reason == "STOP_LOSS")
        target_exits += int(reason == "TAKE_PROFIT")
        peak = max(peak, capital)
        if peak > 0:
            max_drawdown = max(max_drawdown, max(0.0, (peak - capital) / peak * 100.0))
        side = 0
        entry = notional = stop_price = 0.0
        target_price = None

    for index in range(51, len(bars)):
        row = bars[index]
        day = _bar_day(row.get("timestamp"))
        if day != daily_key:
            daily_key = day
            daily_start_equity = capital
            daily_realized = 0.0

        # The signal is known from the prior completed bar and is executed at
        # this bar's open. Only a position still open after that action is
        # checked against this bar's subsequent OHLC range.
        signal = signal_at(index)
        if side and (signal == -side or (strategy_id == "rsi_reversion" and signal == 0)):
            close_at(float(row["open"]), "SIGNAL")

        # Entry is simulated at this bar's open, after the prior completed bar's
        # signal is known. The new/current position is then checked against this
        # same bar's high/low, so an entry-bar stop or target cannot be skipped.
        if side == 0 and signal:
            daily_block = (daily_limit is not None and daily_start_equity > 0
                           and daily_realized <= -(daily_start_equity * daily_limit / 100.0))
            drawdown_block = (drawdown_limit is not None and max_drawdown >= drawdown_limit)
            if capital <= 0:
                daily_blocked += 1
            elif daily_block:
                daily_blocked += 1
            elif drawdown_block:
                drawdown_blocked += 1
            else:
                entry_price = float(row["open"])
                risk_budget = capital * risk_pct / 100.0
                risk_sized_notional = risk_budget / (stop_pct / 100.0)
                allocation_cap = capital * fraction
                notional = min(risk_sized_notional, allocation_cap)
                if notional + 1e-12 < risk_sized_notional:
                    size_cap_hits += 1
                if notional > 0 and entry_price > 0:
                    side = signal
                    entry = entry_price
                    stop_price = entry * (1.0 - stop_pct / 100.0) if side == 1 else entry * (1.0 + stop_pct / 100.0)
                    target_price = (entry * (1.0 + target_pct / 100.0) if side == 1 else entry * (1.0 - target_pct / 100.0)) if target_pct is not None else None

        if side:
            open_price, high, low = float(row["open"]), float(row["high"]), float(row["low"])
            if side == 1:
                stop_hit = low <= stop_price
                target_hit = target_price is not None and high >= target_price
                if stop_hit:
                    close_at(open_price if open_price <= stop_price else stop_price, "STOP_LOSS")
                elif target_hit:
                    close_at(open_price if open_price >= target_price else target_price, "TAKE_PROFIT")
            else:
                stop_hit = high >= stop_price
                target_hit = target_price is not None and low <= target_price
                if stop_hit:
                    close_at(open_price if open_price >= stop_price else stop_price, "STOP_LOSS")
                elif target_hit:
                    close_at(open_price if open_price <= target_price else target_price, "TAKE_PROFIT")

    if side:
        close_at(float(bars[-1]["close"]), "END_OF_WINDOW")
    return {
        "symbol": symbol, "bars": len(bars), "trades": trades,
        "gross_profit": gross_profit, "gross_loss": gross_loss,
        "total_costs": total_costs, "net_pnl": gross_profit - gross_loss - total_costs,
        "ending_capital": capital, "winning_trades": wins, "losing_trades": losses,
        "max_drawdown_pct": max_drawdown, "risk_controls_enabled": True,
        "stop_loss_pct": stop_pct, "take_profit_pct": target_pct,
        "risk_per_trade_pct": risk_pct, "daily_loss_limit_pct": daily_limit,
        "max_drawdown_limit_pct": drawdown_limit,
        "stop_loss_exits": stop_exits, "take_profit_exits": target_exits,
        "daily_limit_blocked_entries": daily_blocked,
        "drawdown_limit_blocked_entries": drawdown_blocked,
        "allocation_cap_applied_count": size_cap_hits,
        "risk_model": "Risk budget / stop distance, capped by the existing per-entry allocation fraction.",
        "currency_note": "Abstract simulation-capital units only; no broker account currency, quote-currency conversion, contract size or pip-value accounting is modeled.",
    }
