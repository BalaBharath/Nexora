"""Per-trade historical replay over locally stored OHLC bars only."""
from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from ..domain.instruments import get_instrument, validate_timeframe
from .automation_store import get_historical_replay, list_historical_replays, save_historical_replay
from .features import ema, rsi_series
from .market_data import get_bars

MAX_BARS_PER_SYMBOL = 20000


def _utc_time(value: str, end_exclusive: bool = False) -> datetime:
    raw = str(value).strip().replace("Z", "+00:00")
    if len(raw) == 10:
        day = date.fromisoformat(raw)
        parsed = datetime.combine(day + (timedelta(days=1) if end_exclusive else timedelta()),
                                  time.min, tzinfo=timezone.utc)
    else:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        parsed = parsed.astimezone(timezone.utc)
    return parsed


def _valid_bar(row: dict[str, Any]) -> bool:
    # Synthetic/demo and explicitly invalid archive rows are never accepted as
    # historical performance evidence. Legacy rows without a quality field
    # retain the database's VALID default for backward compatibility.
    quality = str(row.get("quality") or "VALID").upper()
    if quality not in {"VALID", "RECORDED"}:
        return False
    try:
        values = [float(row[key]) for key in ("open", "high", "low", "close")]
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    if not all(math.isfinite(value) and value > 0 for value in values):
        return False
    open_price, high, low, close = values
    return high >= max(open_price, low, close) and low <= min(open_price, high, close)


def _strategy_signal(strategy_id: str, index: int, fast: list[float], slow: list[float],
                     rsi_values: list[float | None]) -> int:
    previous = index - 1
    if strategy_id == "ema_trend":
        if fast[previous] > slow[previous] and fast[previous - 1] <= slow[previous - 1]:
            return 1
        if fast[previous] < slow[previous] and fast[previous - 1] >= slow[previous - 1]:
            return -1
        return 0
    value = rsi_values[previous]
    if value is not None and value <= 25:
        return 1
    if value is not None and value >= 75:
        return -1
    return 0



def protective_exit_from_ohlc(side: str, *, open_price: float, high: float, low: float,
                              stop_loss: float, take_profit: float | None) -> tuple[float, str] | None:
    """Conservative OHLC exit; if both levels are touched, stop-loss wins."""
    normalized = str(side).upper()
    if normalized not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")
    if normalized == "LONG":
        if open_price <= stop_loss or low <= stop_loss:
            return (min(open_price, stop_loss) if open_price <= stop_loss else stop_loss, "STOP_LOSS")
        if take_profit is not None and (open_price >= take_profit or high >= take_profit):
            return (take_profit, "TAKE_PROFIT")
    else:
        if open_price >= stop_loss or high >= stop_loss:
            return (max(open_price, stop_loss) if open_price >= stop_loss else stop_loss, "STOP_LOSS")
        if take_profit is not None and (open_price <= take_profit or low <= take_profit):
            return (take_profit, "TAKE_PROFIT")
    return None

def simulate_symbol_replay(*, symbol: str, bars: list[dict[str, Any]], strategy_id: str,
                           initial_capital: float, position_fraction: float,
                           cost_bps_per_side: float, slippage_bps_per_side: float,
                           stop_loss_pct: float, take_profit_pct: float | None) -> dict[str, Any]:
    """Pure chronological simulator; signals use the prior completed bar."""
    clean = [dict(row) for row in bars if _valid_bar(row) and row.get("timestamp")]
    clean.sort(key=lambda row: str(row["timestamp"]))
    if len(clean) < 60:
        raise ValueError(f"{symbol} has only {len(clean)} valid bars; at least 60 are required")
    closes = [float(row["close"]) for row in clean]
    fast, slow = ema(closes, 20), ema(closes, 50)
    rsi_values = rsi_series(closes, 14)
    equity = float(initial_capital)
    high_watermark = equity
    max_drawdown = 0.0
    position: dict[str, Any] | None = None
    trades: list[dict[str, Any]] = []
    curve = [{"time": clean[50]["timestamp"], "equity": round(equity, 8), "drawdown_pct": 0.0}]

    def close_trade(raw_exit: float, exit_time: str, reason: str, decision_time: str) -> None:
        nonlocal equity, high_watermark, max_drawdown, position
        assert position is not None
        side = int(position["side_sign"])
        exit_fill = raw_exit * (1.0 - slippage_bps_per_side / 10000.0) if side > 0 else raw_exit * (1.0 + slippage_bps_per_side / 10000.0)
        quantity = float(position["quantity_units"])
        gross = (exit_fill - float(position["entry_fill"])) * quantity * side
        exit_notional = exit_fill * quantity
        commission = (float(position["entry_notional"]) + exit_notional) * cost_bps_per_side / 10000.0
        net = gross - commission
        equity += net
        high_watermark = max(high_watermark, equity)
        drawdown = max(0.0, (high_watermark - equity) / high_watermark * 100.0) if high_watermark > 0 else 0.0
        max_drawdown = max(max_drawdown, drawdown)
        trade = {
            "trade_number": len(trades) + 1,
            "symbol": symbol,
            "strategy_id": strategy_id,
            "side": "LONG" if side > 0 else "SHORT",
            "signal_time": position["signal_time"],
            "entry_time": position["entry_time"],
            "exit_time": exit_time,
            "entry_price": round(float(position["entry_fill"]), 10),
            "exit_price": round(float(exit_fill), 10),
            "stop_loss_price": round(float(position["stop_loss"]), 10),
            "take_profit_price": round(float(position["take_profit"]), 10) if position["take_profit"] is not None else None,
            "quantity_units": round(quantity, 6),
            "gross_pnl_quote_units": round(gross, 8),
            "commission_quote_units": round(commission, 8),
            "net_pnl_quote_units": round(net, 8),
            "return_on_entry_notional_pct": round(net / float(position["entry_notional"]) * 100.0, 8),
            "exit_reason": reason,
            "equity_after": round(equity, 8),
            "drawdown_pct_after": round(drawdown, 8),
            "cost_model": "commission plus adverse entry/exit slippage; archived OHLC only",
        }
        trades.append(trade)
        curve.append({"time": exit_time, "equity": round(equity, 8), "drawdown_pct": round(drawdown, 8)})
        position = None

    for index in range(51, len(clean)):
        bar = clean[index]
        signal = _strategy_signal(strategy_id, index, fast, slow, rsi_values)
        if position is not None:
            side = int(position["side_sign"])
            open_price, high, low = float(bar["open"]), float(bar["high"]), float(bar["low"])
            stop = float(position["stop_loss"])
            target = position["take_profit"]
            hit = protective_exit_from_ohlc("LONG" if side > 0 else "SHORT", open_price=open_price,
                                             high=high, low=low, stop_loss=stop, take_profit=target)
            if hit is not None:
                close_trade(float(hit[0]), str(bar["timestamp"]), hit[1], str(clean[index - 1]["timestamp"]))
                continue
            if signal == -side:
                close_trade(open_price, str(bar["timestamp"]), "OPPOSITE_SIGNAL", str(clean[index - 1]["timestamp"]))
                continue

        if position is None and signal:
            side = signal
            raw_entry = float(bar["open"])
            entry_fill = raw_entry * (1.0 + slippage_bps_per_side / 10000.0) if side > 0 else raw_entry * (1.0 - slippage_bps_per_side / 10000.0)
            notional = equity * position_fraction
            if notional <= 0 or entry_fill <= 0:
                continue
            quantity = notional / entry_fill
            stop_distance = entry_fill * stop_loss_pct / 100.0
            stop = entry_fill - stop_distance if side > 0 else entry_fill + stop_distance
            target = None
            if take_profit_pct is not None:
                target_distance = entry_fill * take_profit_pct / 100.0
                target = entry_fill + target_distance if side > 0 else entry_fill - target_distance
            position = {
                "side_sign": side,
                "signal_time": str(clean[index - 1]["timestamp"]),
                "entry_time": str(bar["timestamp"]),
                "entry_fill": entry_fill,
                "entry_notional": notional,
                "quantity_units": quantity,
                "stop_loss": stop,
                "take_profit": target,
            }
            # The entry fills at this candle's open, so its later high/low can
            # trigger protection within the same candle; do not skip that range.
            entry_bar_hit = protective_exit_from_ohlc("LONG" if side > 0 else "SHORT",
                                                       open_price=raw_entry,
                                                       high=float(bar["high"]), low=float(bar["low"]),
                                                       stop_loss=stop, take_profit=target)
            if entry_bar_hit is not None:
                close_trade(float(entry_bar_hit[0]), str(bar["timestamp"]), entry_bar_hit[1],
                            str(clean[index - 1]["timestamp"]))

    if position is not None:
        last = clean[-1]
        close_trade(float(last["close"]), str(last["timestamp"]), "END_OF_DATA", str(last["timestamp"]))

    wins = [trade for trade in trades if trade["net_pnl_quote_units"] > 0]
    losses = [trade for trade in trades if trade["net_pnl_quote_units"] < 0]
    gross_wins = sum(trade["net_pnl_quote_units"] for trade in wins)
    gross_losses = abs(sum(trade["net_pnl_quote_units"] for trade in losses))
    summary = {
        "symbol": symbol,
        "bars_used": len(clean),
        "first_bar": clean[0]["timestamp"],
        "last_bar": clean[-1]["timestamp"],
        "trade_count": len(trades),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate_pct": round(len(wins) / len(trades) * 100.0, 4) if trades else 0.0,
        "profit_factor": round(gross_wins / gross_losses, 6) if gross_losses > 0 else None,
        "net_pnl_quote_units": round(sum(trade["net_pnl_quote_units"] for trade in trades), 8),
        "ending_capital_quote_units": round(equity, 8),
        "max_drawdown_pct": round(max_drawdown, 8),
        "average_trade_return_pct": round(sum(t["return_on_entry_notional_pct"] for t in trades) / len(trades), 8) if trades else 0.0,
        "equity_curve": curve,
    }
    return {"summary": summary, "trades": trades}


def inspect_local_historical_coverage(*, symbols: list[str], timeframe: str,
                                      start_date: str, end_date: str) -> dict[str, Any]:
    """Inspect existing local OHLC coverage without downloading or mutating data."""
    validate_timeframe(timeframe)
    if not symbols or len(symbols) > 7:
        raise ValueError("Select between one and seven Forex pairs")
    normalized = [str(symbol).upper().replace("/", "").strip() for symbol in symbols]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Duplicate Forex pairs are not allowed")
    if any(get_instrument(symbol) is None for symbol in normalized):
        raise ValueError("Only the seven registered Forex pairs are supported")
    start = _utc_time(start_date)
    end = _utc_time(end_date, end_exclusive=True)
    if start >= end:
        raise ValueError("start_date must be before end_date")
    results = []
    for symbol in normalized:
        source = get_bars(symbol, timeframe, limit=MAX_BARS_PER_SYMBOL)
        selected: list[dict[str, Any]] = []
        for row in source:
            try:
                stamp = _utc_time(str(row["timestamp"]))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if start <= stamp < end and _valid_bar(row):
                selected.append(row)
        selected.sort(key=lambda row: str(row["timestamp"]))
        count = len(selected)
        results.append({
            "symbol": symbol,
            "timeframe": timeframe,
            "valid_bar_count": count,
            "first_bar": selected[0]["timestamp"] if selected else None,
            "last_bar": selected[-1]["timestamp"] if selected else None,
            "minimum_required": 60,
            "ready": count >= 60,
            "status": "READY" if count >= 60 else "INSUFFICIENT_LOCAL_HISTORY",
        })
    return {
        "timeframe": timeframe,
        "start_date": start_date,
        "end_date": end_date,
        "data_source": "existing local OHLC archive",
        "download_performed": False,
        "all_pairs_ready": all(item["ready"] for item in results),
        "pairs": results,
        "live_trading_enabled": False,
    }


def run_historical_trade_replay(*, symbols: list[str], timeframe: str, start_date: str,
                                end_date: str, strategy_id: str = "ema_trend",
                                initial_capital: float = 10000.0, position_fraction: float = 0.10,
                                cost_bps_per_side: float = 2.0, slippage_bps_per_side: float = 1.0,
                                stop_loss_pct: float = 1.0, take_profit_pct: float | None = 2.0) -> dict:
    validate_timeframe(timeframe)
    if strategy_id not in {"ema_trend", "rsi_reversion"}:
        raise ValueError("strategy_id must be ema_trend or rsi_reversion")
    if not symbols or len(symbols) > 7:
        raise ValueError("Select between one and seven Forex pairs")
    normalized = [str(symbol).upper().replace("/", "").strip() for symbol in symbols]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Duplicate Forex pairs are not allowed")
    if any(get_instrument(symbol) is None for symbol in normalized):
        raise ValueError("Only the seven registered Forex pairs are supported")
    values = {
        "initial_capital": (initial_capital, 100.0, 100_000_000.0),
        "position_fraction": (position_fraction, 0.01, 0.50),
        "cost_bps_per_side": (cost_bps_per_side, 0.0, 1000.0),
        "slippage_bps_per_side": (slippage_bps_per_side, 0.0, 1000.0),
        "stop_loss_pct": (stop_loss_pct, 0.01, 20.0),
    }
    parsed = {}
    for name, (raw, low, high) in values.items():
        number = float(raw)
        if not math.isfinite(number) or not low <= number <= high:
            raise ValueError(f"{name} must be between {low:g} and {high:g}")
        parsed[name] = number
    if take_profit_pct is not None:
        target = float(take_profit_pct)
        if not math.isfinite(target) or not 0.01 <= target <= 100.0:
            raise ValueError("take_profit_pct must be between 0.01 and 100")
        take_profit_pct = target

    start = _utc_time(start_date)
    end = _utc_time(end_date, end_exclusive=True)
    if start >= end:
        raise ValueError("start_date must be before end_date")
    outputs = []
    all_trades = []
    for symbol in normalized:
        source = get_bars(symbol, timeframe, limit=MAX_BARS_PER_SYMBOL)
        selected = []
        for row in source:
            try:
                stamp = _utc_time(str(row["timestamp"]))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if start <= stamp < end and _valid_bar(row):
                selected.append(row)
        if len(selected) < 60:
            raise ValueError(f"{symbol} has only {len(selected)} local archive bars in the selected range; at least 60 are required")
        result = simulate_symbol_replay(
            symbol=symbol, bars=selected, strategy_id=strategy_id,
            initial_capital=parsed["initial_capital"], position_fraction=parsed["position_fraction"],
            cost_bps_per_side=parsed["cost_bps_per_side"],
            slippage_bps_per_side=parsed["slippage_bps_per_side"],
            stop_loss_pct=parsed["stop_loss_pct"], take_profit_pct=take_profit_pct,
        )
        outputs.append(result["summary"])
        all_trades.extend(result["trades"])
    config = {
        "symbols": normalized, "timeframe": timeframe, "start_date": start_date,
        "end_date": end_date, "strategy_id": strategy_id, **parsed,
        "take_profit_pct": take_profit_pct, "data_source": "existing local OHLC archive",
    }
    summary = {
        "symbols_processed": len(outputs),
        "total_trade_records": len(all_trades),
        "per_symbol": [{key: value for key, value in item.items() if key != "equity_curve"} for item in outputs],
        "currency_aggregation": "NOT_COMBINED: per-pair P&L remains in each pair's quote-currency units",
        "fill_model": "next-bar open entries; OHLC stop-first exits; adverse slippage and commission",
        "profitability_claim": False,
    }
    replay_id = save_historical_replay(config, summary, all_trades[:10000], outputs)
    return {"replay_id": replay_id, "created_at": datetime.now(timezone.utc).isoformat(),
            "config": config, "summary": summary, "trades": all_trades[:10000],
            "symbol_results": outputs,
            "limitations": [
                "Uses only bars already stored in the local OHLC archive; it downloads no historical data.",
                "OHLC rows may be midpoint, CSV or another stored price basis; bid/ask fills are not inferred.",
                "If both stop and target are touched in one candle, stop-loss is assumed first.",
                "Per-pair P&L is reported in quote-currency units and is not summed across different quote currencies.",
                "Results are research diagnostics, not evidence of future profitability or live readiness.",
            ]}


def historical_replay_list(limit: int = 20) -> dict:
    return {"items": list_historical_replays(limit), "data_source": "local OHLC archive", "live_trading_enabled": False}


def historical_replay_detail(replay_id: str) -> dict | None:
    return get_historical_replay(replay_id)
