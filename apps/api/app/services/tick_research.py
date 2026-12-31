"""Spread-aware research on UTC bars derived from archived bid/ask ticks.

This is a quote-side bar simulator, not an order-book/queue or broker-fill model.
Signals use completed mid-price bars; orders use the first quote of the next bar.
"""
from __future__ import annotations

import json
from datetime import date
from uuid import uuid4

from ..core.database import db_session
from ..domain.instruments import get_instrument
from .event_store import utc_now
from .features import ema, rsi_series
from .tick_bars import MAX_RESEARCH_RANGE_DAYS, TIMEFRAME_MS, read_tick_bars

SUPPORTED_STRATEGIES = {"ema_trend", "rsi_reversion"}
MAX_BACKTEST_BARS = 10_000


def _signal_for_execution_index(strategy_id: str, execution_index: int,
                                fast: list[float], slow: list[float], rsi_values: list[float | None]) -> int:
    """Return a signal based only on bars completed before execution_index."""
    signal_index = execution_index - 1
    previous_index = signal_index - 1
    if strategy_id == "ema_trend":
        if fast[signal_index] > slow[signal_index] and fast[previous_index] <= slow[previous_index]:
            return 1
        if fast[signal_index] < slow[signal_index] and fast[previous_index] >= slow[previous_index]:
            return -1
        return 0
    value = rsi_values[signal_index]
    if value is not None and value < 25:
        return 1
    if value is not None and value > 75:
        return -1
    return 0


def _quote_fill(side: int, action: str, bar: dict, slippage_bps_per_side: float) -> float:
    """Apply OTC quote side and adverse slippage to a simulated fill."""
    slip = float(slippage_bps_per_side) / 10_000.0
    if side == 1 and action == "entry":
        return float(bar["ask_open"]) * (1.0 + slip)
    if side == 1 and action == "exit":
        return float(bar["bid_open"]) * (1.0 - slip)
    if side == -1 and action == "entry":
        return float(bar["bid_open"]) * (1.0 - slip)
    if side == -1 and action == "exit":
        return float(bar["ask_open"]) * (1.0 + slip)
    raise ValueError("side must be 1/-1 and action must be entry/exit")


def _close_fill(side: int, bar: dict, slippage_bps_per_side: float) -> float:
    slip = float(slippage_bps_per_side) / 10_000.0
    return float(bar["bid_close"]) * (1.0 - slip) if side == 1 else float(bar["ask_close"]) * (1.0 + slip)


def run_tick_bar_backtest(
    symbol: str,
    timeframe: str,
    strategy_id: str,
    start_date: date,
    end_date: date,
    initial_equity: float = 10_000.0,
    cost_bps_per_side: float = 0.0,
    slippage_bps_per_side: float = 0.5,
    position_fraction: float = 0.1,
    provider_id: str = "dukascopy_s3",
) -> dict:
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    if strategy_id not in SUPPORTED_STRATEGIES:
        raise ValueError(f"Unsupported strategy: {strategy_id}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if (end_date - start_date).days + 1 > MAX_RESEARCH_RANGE_DAYS:
        raise ValueError(f"A single tick-bar backtest is limited to {MAX_RESEARCH_RANGE_DAYS} calendar days")
    if initial_equity <= 0:
        raise ValueError("initial_equity must be greater than zero")
    if not 0 < position_fraction <= 0.5:
        raise ValueError("position_fraction must be greater than zero and no more than 0.5")
    if not 0 <= cost_bps_per_side <= 1000 or not 0 <= slippage_bps_per_side <= 1000:
        raise ValueError("cost and slippage assumptions must be between 0 and 1000 bps per side")

    bars = read_tick_bars(symbol, timeframe, start_date, end_date, limit=MAX_BACKTEST_BARS, provider_id=provider_id, require_complete=True)
    if len(bars) < 60:
        raise ValueError(f"At least 60 tick-derived {timeframe} bars are required; found {len(bars)}")
    closes = [float(row["mid_close"]) for row in bars]
    fast = ema(closes, 20)
    slow = ema(closes, 50)
    rsi_values = rsi_series(closes, 14)

    equity = float(initial_equity)
    peak_equity = equity
    max_drawdown = 0.0
    side = 0
    entry_fill = 0.0
    entry_notional = 0.0
    entry_index = None
    trade_records: list[dict] = []
    positive_net_pnl = 0.0
    negative_net_pnl = 0.0
    total_commission = 0.0
    round_trip_commission_rate = (2.0 * float(cost_bps_per_side)) / 10_000.0
    spread_weighted_sum = 0.0
    spread_weight = 0

    def close_position(exit_fill: float, exit_index: int) -> None:
        nonlocal equity, side, entry_fill, entry_notional, entry_index
        nonlocal positive_net_pnl, negative_net_pnl, total_commission
        if side == 1:
            gross_return = exit_fill / entry_fill - 1.0
        else:
            gross_return = (entry_fill - exit_fill) / entry_fill
        gross_pnl = entry_notional * gross_return
        commission = entry_notional * round_trip_commission_rate
        net_pnl = gross_pnl - commission
        equity += net_pnl
        total_commission += commission
        if net_pnl > 0:
            positive_net_pnl += net_pnl
        elif net_pnl < 0:
            negative_net_pnl += abs(net_pnl)
        trade_records.append({
            "entry_bar_index": entry_index,
            "exit_bar_index": exit_index,
            "side": "LONG" if side == 1 else "SHORT",
            "entry_fill": round(entry_fill, 8),
            "exit_fill": round(exit_fill, 8),
            "return_before_commission_pct": round(gross_return * 100.0, 6),
            "commission": round(commission, 6),
            "net_pnl": round(net_pnl, 6),
        })
        side = 0
        entry_fill = 0.0
        entry_notional = 0.0
        entry_index = None

    for index in range(51, len(bars)):
        row = bars[index]
        signal = _signal_for_execution_index(strategy_id, index, fast, slow, rsi_values)

        if side and (signal == -side or (strategy_id == "rsi_reversion" and signal == 0)):
            close_position(_quote_fill(side, "exit", row, slippage_bps_per_side), index)

        if not side and signal:
            side = signal
            entry_fill = _quote_fill(side, "entry", row, slippage_bps_per_side)
            entry_notional = equity * float(position_fraction)
            entry_index = index

        spread = max(0.0, float(row["spread_mean"]))
        ticks = max(0, int(row["tick_count"]))
        midpoint = max(1e-12, float(row["mid_close"]))
        spread_weighted_sum += (spread / midpoint) * 10_000.0 * ticks
        spread_weight += ticks

        marked_equity = equity
        if side:
            mark_fill = _close_fill(side, row, slippage_bps_per_side)
            if side == 1:
                open_return = mark_fill / entry_fill - 1.0
            else:
                open_return = (entry_fill - mark_fill) / entry_fill
            marked_equity += entry_notional * open_return - entry_notional * round_trip_commission_rate
        peak_equity = max(peak_equity, marked_equity)
        if peak_equity > 0:
            max_drawdown = max(max_drawdown, (peak_equity - marked_equity) / peak_equity)

    if side:
        close_position(_close_fill(side, bars[-1], slippage_bps_per_side), len(bars) - 1)
        peak_equity = max(peak_equity, equity)
        if peak_equity > 0:
            max_drawdown = max(max_drawdown, (peak_equity - equity) / peak_equity)

    trade_count = len(trade_records)
    winners = sum(1 for trade in trade_records if trade["net_pnl"] > 0)
    losers = sum(1 for trade in trade_records if trade["net_pnl"] < 0)
    profit_factor = positive_net_pnl / negative_net_pnl if negative_net_pnl else (None if positive_net_pnl == 0 else "INF")
    avg_spread_bps = spread_weighted_sum / spread_weight if spread_weight else None
    result = {
        "backtest_id": str(uuid4()),
        "created_at": utc_now(),
        "mode": "TICK_DERIVED_QUOTE_SIDE_RESEARCH",
        "symbol": symbol,
        "provider_id": provider_id,
        "timeframe": timeframe,
        "strategy_id": strategy_id,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "bars": len(bars),
        "initial_equity": round(float(initial_equity), 2),
        "final_equity": round(equity, 2),
        "net_return_pct": round((equity / float(initial_equity) - 1.0) * 100.0, 6),
        "max_drawdown_pct": round(max_drawdown * 100.0, 6),
        "trades": trade_count,
        "winning_trades": winners,
        "losing_trades": losers,
        "win_rate": round(winners / trade_count, 6) if trade_count else 0.0,
        "profit_factor": round(profit_factor, 6) if isinstance(profit_factor, (int, float)) else profit_factor,
        "average_observed_spread_bps": round(avg_spread_bps, 6) if avg_spread_bps is not None else None,
        "total_commission": round(total_commission, 6),
        "cost_bps_per_side": float(cost_bps_per_side),
        "slippage_bps_per_side": float(slippage_bps_per_side),
        "position_fraction": float(position_fraction),
        "execution_model": "Signal from previous completed mid-price bar; next-bar first quote; long entry ask/exit bid; short entry bid/exit ask; adverse slippage applied.",
        "trade_details": trade_records[:250],
        "trade_details_truncated": trade_count > 250,
        "limitations": [
            "Tick-derived UTC bars, not per-order tick replay or an order-book queue simulator",
            "No partial fills, latency, rejected orders or liquidity-impact model",
            "No broker contract multiplier, lot/step size, margin, currency conversion or financing/swap model",
            "The reported pre-commission price return already includes bid/ask spread and slippage; cost_bps_per_side is an additional commission assumption",
            "Only baseline EMA trend and RSI reversion strategies are included",
            "Synthetic demo OHLC fixtures are not tick data and are not profitability evidence",
        ],
    }
    config = {
        "symbol": symbol, "provider_id": provider_id, "timeframe": timeframe, "strategy_id": strategy_id,
        "start_date": start_date.isoformat(), "end_date": end_date.isoformat(),
        "initial_equity": float(initial_equity), "cost_bps_per_side": float(cost_bps_per_side),
        "slippage_bps_per_side": float(slippage_bps_per_side),
        "position_fraction": float(position_fraction),
        "execution_model": result["execution_model"],
    }
    with db_session() as conn:
        conn.execute(
            """INSERT INTO backtest_runs
               (backtest_id,created_at,symbol,timeframe,strategy_id,start_time,end_time,trades,
                net_return_pct,max_drawdown_pct,win_rate,profit_factor,total_cost_bps,config_json,result_json)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                result["backtest_id"], result["created_at"], symbol, timeframe,
                "tick_bar:" + strategy_id, start_date.isoformat(), end_date.isoformat(), trade_count,
                result["net_return_pct"], result["max_drawdown_pct"], result["win_rate"],
                float(result["profit_factor"]) if isinstance(result["profit_factor"], (int, float)) else 0.0,
                (float(cost_bps_per_side) + float(slippage_bps_per_side)) * 2.0,
                json.dumps(config), json.dumps(result),
            ),
        )
    return result


def list_tick_research_backtests(limit: int = 20) -> list[dict]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT backtest_id,created_at,result_json FROM backtest_runs WHERE strategy_id LIKE 'tick_bar:%' ORDER BY created_at DESC LIMIT ?",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    results = []
    for row in rows:
        try:
            item = json.loads(row["result_json"])
            item["backtest_id"] = row["backtest_id"]
            item["created_at"] = row["created_at"]
            results.append(item)
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return results
