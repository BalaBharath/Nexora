"""Deterministic transaction-cost stress runs over the same archived tick bars."""
from __future__ import annotations

from datetime import date
from typing import Any

from .tick_research import run_tick_bar_backtest

SCENARIOS = (("BASELINE", 1.0), ("COST_2X", 2.0), ("COST_3X", 3.0))


def run_tick_cost_sensitivity(*, symbol: str, timeframe: str, strategy_id: str,
                              start_date: date, end_date: date,
                              initial_equity: float = 10_000.0,
                              cost_bps_per_side: float = 0.0,
                              slippage_bps_per_side: float = 0.5,
                              position_fraction: float = 0.1,
                              provider_id: str = "dukascopy_s3") -> dict[str, Any]:
    """Run baseline, 2x and 3x cost assumptions; signals/data stay unchanged.

    The underlying runner stores each scenario as a normal tick-bar backtest.
    The scenarios are deterministic sensitivity tests, not forecasts or proof
    that any particular cost level will occur.
    """
    symbol = symbol.upper().replace("/", "").strip()
    base_cost = float(cost_bps_per_side)
    base_slippage = float(slippage_bps_per_side)
    # Do not silently cap the 2x/3x scenarios: a capped value would no longer
    # represent the multiplier shown in the comparison table.
    if base_cost * 3.0 > 1000.0 or base_slippage * 3.0 > 1000.0:
        raise ValueError("Base commission and slippage must each be no more than 333.333 bps/side so the 3x scenario stays within the backtest limit")
    results = []
    for name, multiplier in SCENARIOS:
        cost = base_cost * multiplier
        slippage = base_slippage * multiplier
        result = run_tick_bar_backtest(
            symbol=symbol, timeframe=timeframe, strategy_id=strategy_id,
            start_date=start_date, end_date=end_date,
            initial_equity=initial_equity,
            cost_bps_per_side=cost,
            slippage_bps_per_side=slippage,
            position_fraction=position_fraction, provider_id=provider_id,
        )
        results.append({
            "scenario": name, "multiplier": multiplier,
            "cost_bps_per_side": cost,
            "slippage_bps_per_side": slippage,
            "backtest": result,
        })
    return {
        "symbol": symbol, "timeframe": timeframe, "strategy_id": strategy_id,
        "provider_id": provider_id,
        "scenarios": results,
        "comparison": [
            {
                "scenario": item["scenario"],
                "trades": item["backtest"]["trades"],
                "net_return_pct": item["backtest"]["net_return_pct"],
                "max_drawdown_pct": item["backtest"]["max_drawdown_pct"],
                "profit_factor": item["backtest"]["profit_factor"],
                "average_observed_spread_bps": item["backtest"]["average_observed_spread_bps"],
                "total_commission": item["backtest"]["total_commission"],
            }
            for item in results
        ],
        "limitations": [
            "All scenarios use the same archived tick-derived bid/ask bars and the same strategy signals.",
            "Spread is already represented by bid/ask-side fills; cost_bps_per_side is additional commission.",
            "Slippage is a deterministic adverse adjustment, not a measured latency or market-impact distribution.",
            "No order-book queue, partial fills, financing, margin or broker contract conversion is modelled.",
        ],
    }
