"""Forex portfolio historical paper replay using stored OHLC bars only.

This is a deterministic baseline simulator. It is not a live broker, order-book
simulator, contract-aware margin engine, or evidence of future profitability.
"""

import json
from datetime import datetime, date, time, timedelta, timezone
from uuid import uuid4

from ..core.database import db_session
from ..domain.instruments import get_instrument, validate_timeframe
from .event_store import utc_now
from .features import ema, rsi_series
from .historical_risk_controls import simulate_historical_symbol_with_risk


def _utc_bound(value: str, end_of_day: bool = False) -> str:
    """Convert a date or ISO timestamp to a comparable UTC ISO timestamp."""
    raw = value.strip().replace("Z", "+00:00")
    if len(raw) == 10:
        day = date.fromisoformat(raw)
        dt = datetime.combine(day, time.max if end_of_day else time.min, tzinfo=timezone.utc)
    else:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


def _signal(strategy_id: str, index: int, fast, slow, rsi_values) -> int:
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


def _simulate_symbol(symbol, bars, starting_capital, strategy_id, cost_bps_per_side, slippage_bps_per_side, position_fraction):
    closes = [float(row["close"]) for row in bars]
    fast = ema(closes, 20)
    slow = ema(closes, 50)
    rsi_values = rsi_series(closes, 14)

    capital = float(starting_capital)
    peak = capital
    max_drawdown = 0.0
    position_side = 0
    entry_price = 0.0
    entry_notional = 0.0
    gross_profit = 0.0
    gross_loss = 0.0
    total_costs = 0.0
    wins = 0
    losses = 0
    trades = 0

    def close_position(exit_price: float):
        nonlocal capital, position_side, entry_price, entry_notional
        nonlocal gross_profit, gross_loss, total_costs, wins, losses, trades
        gross_pnl = entry_notional * ((exit_price / entry_price) - 1.0) * position_side
        round_trip_rate = 2.0 * (cost_bps_per_side + slippage_bps_per_side) / 10000.0
        costs = entry_notional * round_trip_rate
        net_pnl = gross_pnl - costs
        if gross_pnl > 0:
            gross_profit += gross_pnl
        elif gross_pnl < 0:
            gross_loss += abs(gross_pnl)
        total_costs += costs
        capital += net_pnl
        trades += 1
        if net_pnl > 0:
            wins += 1
        elif net_pnl < 0:
            losses += 1
        position_side = 0
        entry_price = 0.0
        entry_notional = 0.0

    # The signal is read from the prior completed candle; a fill is simulated
    # at the next candle's open to avoid using the current candle's close.
    for index in range(51, len(bars)):
        signal = _signal(strategy_id, index, fast, slow, rsi_values)
        if position_side and (signal == -position_side or (strategy_id == "rsi_reversion" and signal == 0)):
            close_position(float(bars[index]["open"]))
        if not position_side and signal:
            position_side = signal
            entry_price = float(bars[index]["open"])
            entry_notional = max(0.0, capital * position_fraction)
        peak = max(peak, capital)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - capital) / peak)

    if position_side:
        close_position(float(bars[-1]["close"]))
        peak = max(peak, capital)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - capital) / peak)

    return {
        "symbol": symbol,
        "bars": len(bars),
        "trades": trades,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "total_costs": total_costs,
        "net_pnl": gross_profit - gross_loss - total_costs,
        "ending_capital": capital,
        "winning_trades": wins,
        "losing_trades": losses,
        "max_drawdown_pct": max_drawdown * 100.0,
    }


def run_historical_paper(
    symbols,
    timeframe,
    start_date,
    end_date,
    initial_capital=100000,
    strategy_id="ema_trend",
    cost_bps_per_side=2.0,
    slippage_bps_per_side=1.0,
    position_fraction=0.1,
    risk_controls_enabled=False,
    stop_loss_pct=1.0,
    take_profit_pct=2.0,
    risk_per_trade_pct=0.5,
    daily_loss_limit_pct=3.0,
    max_drawdown_limit_pct=10.0,
):
    validate_timeframe(timeframe)
    start_bound = _utc_bound(start_date, end_of_day=False)
    end_bound = _utc_bound(end_date, end_of_day=True)
    if start_bound > end_bound:
        raise ValueError("Start date must be on or before end date")
    if not symbols:
        raise ValueError("Select at least one Forex pair")
    if initial_capital <= 0:
        raise ValueError("Starting capital must be greater than zero")
    if not 0 < position_fraction <= 0.5:
        raise ValueError("Capital allocation per entry must be greater than 0 and no more than 50%")
    if risk_controls_enabled:
        if not 0.01 <= float(stop_loss_pct) <= 20.0:
            raise ValueError("stop_loss_pct must be between 0.01 and 20")
        if take_profit_pct is not None and not 0.01 <= float(take_profit_pct) <= 100.0:
            raise ValueError("take_profit_pct must be between 0.01 and 100")
        if not 0.01 <= float(risk_per_trade_pct) <= 2.0:
            raise ValueError("risk_per_trade_pct must be between 0.01 and 2")
        if daily_loss_limit_pct is not None and not 0.01 <= float(daily_loss_limit_pct) <= 50.0:
            raise ValueError("daily_loss_limit_pct must be between 0.01 and 50")
        if max_drawdown_limit_pct is not None and not 0.01 <= float(max_drawdown_limit_pct) <= 90.0:
            raise ValueError("max_drawdown_limit_pct must be between 0.01 and 90")

    selected = []
    for symbol in symbols:
        instrument = get_instrument(symbol)
        if not instrument:
            raise ValueError(f"Unknown research instrument: {symbol}")
        if instrument["symbol"] not in selected:
            selected.append(instrument["symbol"])

    # Each selected market receives an equal sub-account. If a market lacks
    # enough bars, its share remains untouched rather than being reassigned.
    sub_account = float(initial_capital) / len(selected)
    results = []
    skipped = []
    for symbol in selected:
        with db_session() as conn:
            rows = conn.execute(
                """SELECT timestamp, open, high, low, close, volume, source, quality
                   FROM bars
                   WHERE symbol=? AND timeframe=? AND timestamp>=? AND timestamp<=?
                   ORDER BY timestamp ASC""",
                (symbol, timeframe, start_bound, end_bound),
            ).fetchall()
        bars = [dict(row) for row in rows]
        if len(bars) < 60:
            skipped.append({"symbol": symbol, "reason": f"Only {len(bars)} bars in the selected window; at least 60 are required"})
            continue
        if risk_controls_enabled:
            results.append(simulate_historical_symbol_with_risk(
                symbol=symbol, bars=bars, starting_capital=sub_account, strategy_id=strategy_id,
                cost_bps_per_side=float(cost_bps_per_side),
                slippage_bps_per_side=float(slippage_bps_per_side),
                position_fraction=float(position_fraction), stop_loss_pct=float(stop_loss_pct),
                take_profit_pct=float(take_profit_pct) if take_profit_pct is not None else None,
                risk_per_trade_pct=float(risk_per_trade_pct),
                daily_loss_limit_pct=float(daily_loss_limit_pct) if daily_loss_limit_pct is not None else None,
                max_drawdown_limit_pct=float(max_drawdown_limit_pct) if max_drawdown_limit_pct is not None else None,
            ))
        else:
            results.append(_simulate_symbol(
                symbol, bars, sub_account, strategy_id,
                float(cost_bps_per_side), float(slippage_bps_per_side), float(position_fraction),
            ))

    if not results:
        reasons = "; ".join(f"{item['symbol']}: {item['reason']}" for item in skipped)
        raise ValueError(f"No selected market has enough stored bars for this date range. {reasons}")

    gross_profit = sum(item["gross_profit"] for item in results)
    gross_loss = sum(item["gross_loss"] for item in results)
    total_costs = sum(item["total_costs"] for item in results)
    net_pnl = gross_profit - gross_loss - total_costs
    trade_count = sum(item["trades"] for item in results)
    winning_trades = sum(item["winning_trades"] for item in results)
    losing_trades = sum(item["losing_trades"] for item in results)
    ending_capital = float(initial_capital) + net_pnl
    initial_capital = float(initial_capital)

    summary = {
        "backtest_id": str(uuid4()),
        "created_at": utc_now(),
        "mode": "HISTORICAL_PAPER",
        "timeframe": timeframe,
        "start_date": start_date,
        "end_date": end_date,
        "strategy_id": strategy_id,
        "requested_symbols": selected,
        "processed_symbols": [item["symbol"] for item in results],
        "skipped_symbols": skipped,
        "initial_capital": initial_capital,
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "gross_pnl": round(gross_profit - gross_loss, 2),
        "total_costs": round(total_costs, 2),
        "net_pnl": round(net_pnl, 2),
        "ending_capital": round(ending_capital, 2),
        "net_return_pct": round((net_pnl / initial_capital) * 100.0, 4),
        "trade_count": trade_count,
        "winning_trades": winning_trades,
        "losing_trades": losing_trades,
        "max_drawdown_pct": round(max((item["max_drawdown_pct"] for item in results), default=0.0), 4),
        "position_fraction": float(position_fraction),
        "risk_controls_enabled": bool(risk_controls_enabled),
        "stop_loss_pct": float(stop_loss_pct) if risk_controls_enabled else None,
        "take_profit_pct": float(take_profit_pct) if risk_controls_enabled and take_profit_pct is not None else None,
        "risk_per_trade_pct": float(risk_per_trade_pct) if risk_controls_enabled else None,
        "daily_loss_limit_pct": float(daily_loss_limit_pct) if risk_controls_enabled and daily_loss_limit_pct is not None else None,
        "max_drawdown_limit_pct": float(max_drawdown_limit_pct) if risk_controls_enabled and max_drawdown_limit_pct is not None else None,
        "risk_control_summary": ({
            "stop_loss_exits": sum(int(item.get("stop_loss_exits", 0)) for item in results),
            "take_profit_exits": sum(int(item.get("take_profit_exits", 0)) for item in results),
            "daily_limit_blocked_entries": sum(int(item.get("daily_limit_blocked_entries", 0)) for item in results),
            "drawdown_limit_blocked_entries": sum(int(item.get("drawdown_limit_blocked_entries", 0)) for item in results),
            "per_symbol": [{key: item.get(key) for key in ("symbol", "stop_loss_exits", "take_profit_exits", "max_drawdown_pct", "currency_note")} for item in results],
        } if risk_controls_enabled else None),
        "cost_bps_per_side": float(cost_bps_per_side),
        "slippage_bps_per_side": float(slippage_bps_per_side),
        "capital_allocation": "Equal sub-account per selected Forex pair; unavailable pair allocations remain in cash",
        "detail_policy": "Trade-level order details are deliberately not returned by this summary endpoint",
        "limitations": [
            "OHLC bar replay only; no tick/order-book reconstruction",
            "Baseline EMA/RSI rules only; not the full autonomous agent research system",
            "No contract multiplier, currency conversion, financing, exchange taxes or broker margin model",
            "Cost and slippage are user-supplied assumptions",
            "Risk-aware mode uses OHLC protective levels; if stop and target are both touched in one candle, stop is assumed first",
            "Risk-aware mode reports abstract simulation-capital units, not broker account currency or quote-currency P&L",
            "Not a live broker execution or profitability guarantee",
        ],
    }

    if risk_controls_enabled:
        summary["simulation_unit"] = "ABSTRACT_UNSPECIFIED_CAPITAL_UNITS"
        summary["financial_unit_note"] = "Simulation-capital units only; no broker account currency, quote-currency conversion, contract size or pip-value accounting is modeled."
        summary["max_drawdown_scope"] = "WORST_SINGLE_SYMBOL"
        summary["per_symbol_results"] = [{
            "symbol": item["symbol"],
            "starting_capital_units": round(sub_account, 2),
            "net_pnl_units": round(float(item["net_pnl"]), 2),
            "ending_capital_units": round(float(item["ending_capital"]), 2),
            "trade_count": int(item["trades"]),
            "max_drawdown_pct": round(float(item["max_drawdown_pct"]), 4),
            "stop_loss_exits": int(item.get("stop_loss_exits", 0)),
            "take_profit_exits": int(item.get("take_profit_exits", 0)),
            "daily_limit_blocked_entries": int(item.get("daily_limit_blocked_entries", 0)),
            "drawdown_limit_blocked_entries": int(item.get("drawdown_limit_blocked_entries", 0)),
        } for item in results]

    config = {
        "symbols": selected,
        "timeframe": timeframe,
        "start_date": start_date,
        "end_date": end_date,
        "initial_capital": initial_capital,
        "strategy_id": strategy_id,
        "cost_bps_per_side": float(cost_bps_per_side),
        "slippage_bps_per_side": float(slippage_bps_per_side),
        "position_fraction": float(position_fraction),
        "risk_controls_enabled": bool(risk_controls_enabled),
        "stop_loss_pct": float(stop_loss_pct) if risk_controls_enabled else None,
        "take_profit_pct": float(take_profit_pct) if risk_controls_enabled and take_profit_pct is not None else None,
        "risk_per_trade_pct": float(risk_per_trade_pct) if risk_controls_enabled else None,
        "daily_loss_limit_pct": float(daily_loss_limit_pct) if risk_controls_enabled and daily_loss_limit_pct is not None else None,
        "max_drawdown_limit_pct": float(max_drawdown_limit_pct) if risk_controls_enabled and max_drawdown_limit_pct is not None else None,
    }
    with db_session() as conn:
        conn.execute(
            """INSERT INTO backtest_runs
               (backtest_id, created_at, symbol, timeframe, strategy_id, start_time, end_time,
                trades, net_return_pct, max_drawdown_pct, win_rate, profit_factor,
                total_cost_bps, config_json, result_json)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                summary["backtest_id"], summary["created_at"], "FOREX_PORTFOLIO", timeframe,
                "historical_paper:" + strategy_id, start_bound, end_bound, trade_count,
                summary["net_return_pct"], summary["max_drawdown_pct"],
                winning_trades / trade_count if trade_count else 0.0,
                gross_profit / gross_loss if gross_loss > 0 else 0.0,
                (float(cost_bps_per_side) + float(slippage_bps_per_side)) * 2.0,
                json.dumps(config), json.dumps(summary),
            ),
        )
    return summary


def list_historical_paper_runs(limit=20):
    with db_session() as conn:
        rows = conn.execute(
            """SELECT backtest_id, created_at, result_json
               FROM backtest_runs
               WHERE strategy_id LIKE 'historical_paper:%'
               ORDER BY created_at DESC LIMIT ?""",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    items = []
    for row in rows:
        try:
            item = json.loads(row["result_json"])
            item["backtest_id"] = row["backtest_id"]
            item["created_at"] = row["created_at"]
            items.append(item)
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return items
