"""Chronological expanding-window validation for archived quote-side tick bars.

No model or strategy parameters are fitted here. The training and validation
windows are diagnostics; the out-of-sample windows are evaluated using the
same fixed baseline strategy rules. Every segment starts flat, and open trades
are closed at the segment boundary.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from ..core.database import db_session
from ..domain.instruments import get_instrument
from .event_store import utc_now
from .features import ema, rsi_series
from .tick_bars import MAX_RESEARCH_RANGE_DAYS, read_tick_bars
from .tick_research import (
    MAX_BACKTEST_BARS, SUPPORTED_STRATEGIES,
    _close_fill, _quote_fill, _signal_for_execution_index,
)

MIN_SEGMENT_BARS = 60
DEFAULT_FOLDS = 5


def _segment_metrics(*, bars: list[dict[str, Any]], start_index: int, end_index: int,
                     strategy_id: str, fast: list[float], slow: list[float],
                     rsi_values: list[float | None], initial_equity: float,
                     cost_bps_per_side: float, slippage_bps_per_side: float,
                     position_fraction: float) -> dict[str, Any]:
    segment_bars = end_index - start_index
    if segment_bars < MIN_SEGMENT_BARS:
        raise ValueError(
            f"A validation segment needs at least {MIN_SEGMENT_BARS} bars; found {segment_bars}"
        )

    equity = float(initial_equity)
    peak = equity
    max_drawdown = 0.0
    side = 0
    entry_fill = 0.0
    entry_notional = 0.0
    round_trip_commission_rate = 2.0 * float(cost_bps_per_side) / 10_000.0
    net_pnls: list[float] = []
    total_commission = 0.0
    spread_weighted = 0.0
    spread_weight = 0

    def close_position(fill: float) -> None:
        nonlocal equity, side, entry_fill, entry_notional, total_commission
        gross_return = (fill / entry_fill - 1.0) if side == 1 else ((entry_fill - fill) / entry_fill)
        gross_pnl = entry_notional * gross_return
        commission = entry_notional * round_trip_commission_rate
        net_pnl = gross_pnl - commission
        equity += net_pnl
        total_commission += commission
        net_pnls.append(net_pnl)
        side = 0
        entry_fill = 0.0
        entry_notional = 0.0

    # EMA/RSI arrays are computed in chronological order over the complete
    # selected history. Values at an index depend only on earlier bars.
    first_execution = max(51, start_index)
    for index in range(first_execution, end_index):
        row = bars[index]
        signal = _signal_for_execution_index(strategy_id, index, fast, slow, rsi_values)
        if side and (signal == -side or (strategy_id == "rsi_reversion" and signal == 0)):
            close_position(_quote_fill(side, "exit", row, slippage_bps_per_side))
        if not side and signal:
            side = signal
            entry_fill = _quote_fill(side, "entry", row, slippage_bps_per_side)
            entry_notional = equity * float(position_fraction)

        spread = max(0.0, float(row.get("spread_mean") or 0.0))
        ticks = max(0, int(row.get("tick_count") or 0))
        midpoint = max(1e-12, float(row["mid_close"]))
        spread_weighted += spread / midpoint * 10_000.0 * ticks
        spread_weight += ticks

        marked_equity = equity
        if side:
            mark_fill = float(row["bid_close"]) * (1.0 - slippage_bps_per_side / 10_000.0) if side == 1 else float(row["ask_close"]) * (1.0 + slippage_bps_per_side / 10_000.0)
            open_return = (mark_fill / entry_fill - 1.0) if side == 1 else ((entry_fill - mark_fill) / entry_fill)
            marked_equity += entry_notional * open_return - entry_notional * round_trip_commission_rate
        peak = max(peak, marked_equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - marked_equity) / peak)

    if side:
        close_position(_close_fill(side, bars[end_index - 1], slippage_bps_per_side))
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)

    winners = sum(1 for value in net_pnls if value > 0)
    losers = sum(1 for value in net_pnls if value < 0)
    gross_wins = sum(value for value in net_pnls if value > 0)
    gross_losses = abs(sum(value for value in net_pnls if value < 0))
    profit_factor = gross_wins / gross_losses if gross_losses else (None if gross_wins == 0 else "INF")
    net_pnl = equity - float(initial_equity)
    return {
        "bars": segment_bars,
        "trades": len(net_pnls),
        "winning_trades": winners,
        "losing_trades": losers,
        "win_rate": winners / len(net_pnls) if net_pnls else 0.0,
        "positive_net_pnl": round(gross_wins, 6),
        "negative_net_pnl": round(gross_losses, 6),
        "net_pnl": round(net_pnl, 6),
        "net_return_pct": round(net_pnl / float(initial_equity) * 100.0, 6),
        "max_drawdown_pct": round(max_drawdown * 100.0, 6),
        "profit_factor": round(profit_factor, 6) if isinstance(profit_factor, (int, float)) else profit_factor,
        "total_commission": round(total_commission, 6),
        "average_observed_spread_bps": round(spread_weighted / spread_weight, 6) if spread_weight else None,
        "initial_equity": float(initial_equity),
        "ending_equity": round(equity, 6),
        "positions_carried_into_segment": False,
        "open_position_closed_at_segment_end": True,
    }


def run_walk_forward_validation(*, symbol: str, timeframe: str, strategy_id: str,
                                start_date: date, end_date: date,
                                initial_equity: float = 10_000.0,
                                cost_bps_per_side: float = 0.0,
                                slippage_bps_per_side: float = 0.5,
                                position_fraction: float = 0.1,
                                provider_id: str = "dukascopy_s3",
                                folds: int = DEFAULT_FOLDS) -> dict[str, Any]:
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    if strategy_id not in SUPPORTED_STRATEGIES:
        raise ValueError(f"Unsupported strategy: {strategy_id}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if (end_date - start_date).days + 1 > MAX_RESEARCH_RANGE_DAYS:
        raise ValueError(f"A walk-forward request is limited to {MAX_RESEARCH_RANGE_DAYS} calendar days")
    if initial_equity <= 0:
        raise ValueError("initial_equity must be greater than zero")
    if not 0 < position_fraction <= 0.5:
        raise ValueError("position_fraction must be greater than zero and no more than 0.5")
    if not 0 <= cost_bps_per_side <= 1000 or not 0 <= slippage_bps_per_side <= 1000:
        raise ValueError("cost and slippage assumptions must be between 0 and 1000 bps per side")
    if not 3 <= int(folds) <= 5:
        raise ValueError("folds must be between 3 and 5")
    provider_id = str(provider_id).strip()
    if not provider_id or len(provider_id) > 80:
        raise ValueError("provider_id must contain 1 to 80 characters")

    bars = read_tick_bars(
        symbol, timeframe, start_date, end_date,
        limit=MAX_BACKTEST_BARS, provider_id=provider_id, require_complete=True,
    )
    count = len(bars)
    if count > MAX_BACKTEST_BARS:
        raise ValueError(f"Selected archive exceeds the safe limit of {MAX_BACKTEST_BARS} bars; narrow the date range")
    # Each fold uses a 10% validation window and a 10% OOS window. The
    # expanding training prefix starts at 40% for five folds and adjusts so
    # the final OOS window ends exactly at the end of the selected dataset.
    initial_train_fraction = 1.0 - (int(folds) + 1) * 0.10
    growth_fraction = 0.10
    if initial_train_fraction <= 0:
        raise ValueError("Not enough initial training history for the selected fold count")
    if count < 600:
        raise ValueError(f"At least 600 tick-derived bars are required for {folds} chronological folds; found {count}")

    closes = [float(row["mid_close"]) for row in bars]
    if any(not math.isfinite(value) or value <= 0 for value in closes):
        raise ValueError("Tick-derived mid closes must be finite positive prices")
    fast, slow, rsi_values = ema(closes, 20), ema(closes, 50), rsi_series(closes, 14)

    def stamp(index: int) -> str:
        value = int(bars[index]["bucket_start_ts_ms"])
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).isoformat()

    fold_results = []
    all_test_metrics = []
    for fold_index in range(int(folds)):
        train_end = int(count * (initial_train_fraction + fold_index * growth_fraction))
        validation_end = int(count * (initial_train_fraction + (fold_index + 1) * growth_fraction))
        test_end = int(count * (initial_train_fraction + (fold_index + 2) * growth_fraction))
        test_end = min(count, test_end)
        if train_end < 120 or validation_end - train_end < MIN_SEGMENT_BARS or test_end - validation_end < MIN_SEGMENT_BARS:
            raise ValueError(
                "The selected history is too short for the requested folds. Increase the date range or reduce folds."
            )

        train = _segment_metrics(
            bars=bars, start_index=0, end_index=train_end, strategy_id=strategy_id,
            fast=fast, slow=slow, rsi_values=rsi_values, initial_equity=initial_equity,
            cost_bps_per_side=cost_bps_per_side, slippage_bps_per_side=slippage_bps_per_side,
            position_fraction=position_fraction,
        )
        validation = _segment_metrics(
            bars=bars, start_index=train_end, end_index=validation_end, strategy_id=strategy_id,
            fast=fast, slow=slow, rsi_values=rsi_values, initial_equity=initial_equity,
            cost_bps_per_side=cost_bps_per_side, slippage_bps_per_side=slippage_bps_per_side,
            position_fraction=position_fraction,
        )
        out_of_sample = _segment_metrics(
            bars=bars, start_index=validation_end, end_index=test_end, strategy_id=strategy_id,
            fast=fast, slow=slow, rsi_values=rsi_values, initial_equity=initial_equity,
            cost_bps_per_side=cost_bps_per_side, slippage_bps_per_side=slippage_bps_per_side,
            position_fraction=position_fraction,
        )
        all_test_metrics.append(out_of_sample)
        fold_results.append({
            "fold": fold_index + 1,
            "train": {"start": stamp(0), "last_bar_start": stamp(train_end - 1), **train},
            "validation": {"start": stamp(train_end), "last_bar_start": stamp(validation_end - 1), **validation},
            "out_of_sample": {"start": stamp(validation_end), "last_bar_start": stamp(test_end - 1), **out_of_sample},
        })

    total_oos_net_pnl = sum(item["net_pnl"] for item in all_test_metrics)
    total_oos_starting_equity = float(initial_equity) * len(all_test_metrics)
    oos_trade_count = sum(item["trades"] for item in all_test_metrics)
    oos_wins = sum(item["winning_trades"] for item in all_test_metrics)
    oos_losses = sum(item["losing_trades"] for item in all_test_metrics)
    oos_positive_net_pnl = sum(item["positive_net_pnl"] for item in all_test_metrics)
    oos_negative_net_pnl = sum(item["negative_net_pnl"] for item in all_test_metrics)
    digest = hashlib.sha256()
    for row in bars:
        digest.update(
            f"{row['bucket_start_ts_ms']}|{row['bid_open']}|{row['ask_open']}|{row['mid_close']}|{row['bid_close']}|{row['ask_close']}\n".encode()
        )
    result = {
        "run_id": str(uuid4()), "created_at": utc_now(),
        "mode": "CHRONOLOGICAL_TICK_BAR_WALK_FORWARD",
        "symbol": symbol, "timeframe": timeframe, "strategy_id": strategy_id,
        "provider_id": provider_id, "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(), "bars": count,
        "dataset_sha256": digest.hexdigest(), "fold_count": len(fold_results),
        "folds": fold_results,
        "out_of_sample_summary": {
            "test_windows": len(all_test_metrics),
            "total_trades": oos_trade_count,
            "winning_trades": oos_wins, "losing_trades": oos_losses,
            "win_rate": oos_wins / oos_trade_count if oos_trade_count else 0.0,
            "average_window_net_return_pct": round(
                total_oos_net_pnl / total_oos_starting_equity * 100.0, 6
            ),
            "total_window_net_pnl": round(total_oos_net_pnl, 6),
            "worst_window_drawdown_pct": round(
                max((item["max_drawdown_pct"] for item in all_test_metrics), default=0.0), 6
            ),
            "aggregate_profit_factor": round(oos_positive_net_pnl / oos_negative_net_pnl, 6) if oos_negative_net_pnl else (None if oos_positive_net_pnl == 0 else "INF"),
            "starting_equity_per_window": float(initial_equity),
            "independent_test_windows": True,
        },
        "assumptions": {
            "initial_equity_per_segment": float(initial_equity),
            "cost_bps_per_side": float(cost_bps_per_side),
            "slippage_bps_per_side": float(slippage_bps_per_side),
            "position_fraction": float(position_fraction),
            "execution_model": "Previous completed mid bar signal; next bar bid/ask open entry/exit; adverse slippage; commission charged round trip; segment flattened at end.",
            "training_window_policy": "Expanding chronological prefix; no parameter fitting or optimisation is performed in this release.",
            "warmup_policy": "Indicators are computed causally from the start of the selected archive; positions are reset to flat at each segment boundary.",
        },
        "interpretation": "Research diagnostics only. Fixed baseline rules are evaluated chronologically; this is not machine-learning training, strategy optimisation, statistical proof or a profitability guarantee.",
        "limitations": [
            "Uses tick-derived quote OHLC bars, not individual tick-by-tick order replay or order-book depth.",
            "Only baseline EMA trend and RSI reversion strategies are supported.",
            "No parameter selection, model fitting, broker margin, financing, partial fills, latency distribution or liquidity impact is modelled.",
            "All windows are evaluated independently from flat with fixed initial equity; pooled OOS return is the mean return across independent test windows.",
            "Synthetic demo OHLC data is not accepted; the runner reads the provider-scoped tick-bar archive only.",
        ],
    }
    with db_session() as conn:
        conn.execute(
            """INSERT INTO research_experiments
               (experiment_id,created_at,name,hypothesis,status,metrics_json,notes)
               VALUES(?,?,?,?,?,?,?)""",
            (result["run_id"], result["created_at"],
             f"Walk-forward {symbol} {timeframe} {strategy_id}",
             "Measure fixed-strategy consistency across sequential chronological windows.",
             "COMPLETED", json.dumps(result, sort_keys=True),
             "No parameters were trained or optimized; inspect per-fold validation and OOS results."),
        )
    return result


def list_walk_forward_runs(limit: int = 20) -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            """SELECT experiment_id,created_at,metrics_json FROM research_experiments
               WHERE name LIKE 'Walk-forward %' ORDER BY created_at DESC LIMIT ?""",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    output = []
    for row in rows:
        try:
            item = json.loads(row["metrics_json"])
            item["run_id"] = row["experiment_id"]
            item["created_at"] = row["created_at"]
            output.append(item)
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return output
