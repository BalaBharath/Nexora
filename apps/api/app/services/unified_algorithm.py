"""Versioned, deterministic strategy contract shared by live and replay inputs."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any

from ..domain.instruments import get_instrument, validate_timeframe
from .features import ema, rsi_series

ENGINE_VERSION = "5.2.0"

STRATEGIES: dict[str, dict[str, Any]] = {
    "ema_trend": {
        "name": "EMA Trend Baseline",
        "version": "1.0.0",
        "description": "A completed-bar EMA crossover. LONG/SHORT is emitted only on a new crossover.",
        "parameters": {"fast_period": 20, "slow_period": 50, "stop_loss_pct": 0.5, "take_profit_pct": 1.0},
        "minimum_bars": 52,
    },
    "rsi_reversion": {
        "name": "RSI Mean-Reversion Baseline",
        "version": "1.0.0",
        "description": "A completed-bar RSI threshold baseline. LONG below the oversold threshold; SHORT above overbought.",
        "parameters": {"rsi_period": 14, "oversold": 25.0, "overbought": 75.0, "stop_loss_pct": 0.5, "take_profit_pct": 1.0},
        "minimum_bars": 16,
    },
}


def _utc(value: Any, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp with an explicit timezone") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include an explicit timezone")
    return parsed.astimezone(timezone.utc)


def _finite(value: Any, field: str, *, minimum: float | None = None,
            maximum: float | None = None) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be a finite number")
    if minimum is not None and number < minimum:
        raise ValueError(f"{field} must be >= {minimum}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{field} must be <= {maximum}")
    return number


def list_strategy_definitions() -> dict[str, Any]:
    return {
        "engine_version": ENGINE_VERSION,
        "contract": "MarketSnapshot -> StrategyDecision -> separate risk review -> paper execution",
        "strategies": [
            {"strategy_id": key, **value, "status": "RESEARCH_ONLY"}
            for key, value in STRATEGIES.items()
        ],
        "safety": {"orders_created": 0, "broker_orders_sent": 0, "live_trading_enabled": False},
    }


def _normalise_bars(bars: list[dict[str, Any]], as_of: datetime) -> list[dict[str, Any]]:
    if not isinstance(bars, list) or len(bars) > 2000:
        raise ValueError("bars must contain between 1 and 2000 records")
    clean: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(bars):
        if not isinstance(raw, dict):
            raise ValueError(f"bars[{index}] must be an object")
        quality = str(raw.get("quality") or "VALID").upper()
        if quality not in {"VALID", "RECORDED", "DERIVED_COMPLETE"}:
            raise ValueError(f"bars[{index}] has non-researchable quality {quality}")
        stamp_raw = raw.get("bar_close_time") or raw.get("timestamp") or raw.get("time")
        close_time = _utc(stamp_raw, f"bars[{index}].bar_close_time")
        available_raw = raw.get("available_at") or raw.get("availability_time") or stamp_raw
        available_at = _utc(available_raw, f"bars[{index}].available_at")
        if close_time > as_of:
            raise ValueError("Future-data leakage blocked: a bar closes after the decision cutoff")
        if available_at > as_of:
            raise ValueError("Future-data leakage blocked: a bar was not available at the decision cutoff")
        try:
            prices = {key: float(raw[key]) for key in ("open", "high", "low", "close")}
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"bars[{index}] is missing valid OHLC prices") from exc
        if not all(math.isfinite(value) and value > 0 for value in prices.values()):
            raise ValueError(f"bars[{index}] contains non-positive or non-finite prices")
        if prices["high"] < max(prices["open"], prices["low"], prices["close"]):
            raise ValueError(f"bars[{index}] has an invalid high")
        if prices["low"] > min(prices["open"], prices["high"], prices["close"]):
            raise ValueError(f"bars[{index}] has an invalid low")
        key = close_time.isoformat()
        if key in seen:
            raise ValueError("Duplicate bar close timestamps are not allowed")
        seen.add(key)
        clean.append({
            **prices,
            "timestamp": key,
            "available_at": available_at.isoformat(),
            "bar_id": str(raw.get("bar_id") or raw.get("id") or key),
            "source": str(raw.get("source") or raw.get("source_name") or "unspecified"),
        })
    clean.sort(key=lambda row: row["timestamp"])
    return clean


def _parameters(strategy_id: str, supplied: dict[str, Any] | None) -> dict[str, float | int]:
    defaults = dict(STRATEGIES[strategy_id]["parameters"])
    supplied = supplied or {}
    if not isinstance(supplied, dict):
        raise ValueError("parameters must be an object")
    unknown = set(supplied).difference(defaults)
    if unknown:
        raise ValueError("Unsupported strategy parameters: " + ", ".join(sorted(unknown)))
    merged = {**defaults, **supplied}
    if strategy_id == "ema_trend":
        fast = int(_finite(merged["fast_period"], "fast_period", minimum=5, maximum=100))
        slow = int(_finite(merged["slow_period"], "slow_period", minimum=fast + 1, maximum=300))
        merged["fast_period"], merged["slow_period"] = fast, slow
    else:
        period = int(_finite(merged["rsi_period"], "rsi_period", minimum=5, maximum=50))
        oversold = _finite(merged["oversold"], "oversold", minimum=1, maximum=45)
        overbought = _finite(merged["overbought"], "overbought", minimum=55, maximum=99)
        if oversold >= overbought:
            raise ValueError("oversold must be below overbought")
        merged["rsi_period"], merged["oversold"], merged["overbought"] = period, oversold, overbought
    merged["stop_loss_pct"] = _finite(merged["stop_loss_pct"], "stop_loss_pct", minimum=0.01, maximum=20)
    merged["take_profit_pct"] = _finite(merged["take_profit_pct"], "take_profit_pct", minimum=0.01, maximum=100)
    return merged


def evaluate_strategy(
    *, strategy_id: str, symbol: str, timeframe: str, bars: list[dict[str, Any]],
    decision_time: str, parameters: dict[str, Any] | None = None,
    cost_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one registered strategy against only bars available by decision_time.

    This function is pure: it creates no database records, paper orders or broker requests.
    """
    strategy_id = str(strategy_id).strip()
    if strategy_id not in STRATEGIES:
        raise ValueError(f"Unsupported strategy_id. Use: {', '.join(STRATEGIES)}")
    normalized_symbol = str(symbol).upper().replace("/", "").strip()
    if not get_instrument(normalized_symbol):
        raise ValueError(f"Unknown active Forex pair: {normalized_symbol}")
    validate_timeframe(timeframe)
    cutoff = _utc(decision_time, "decision_time")
    clean = _normalise_bars(bars, cutoff)
    config = _parameters(strategy_id, parameters)
    minimum = (int(config["slow_period"]) + 2 if strategy_id == "ema_trend"
               else int(config["rsi_period"]) + 2)
    if len(clean) < minimum:
        raise ValueError(f"{strategy_id} requires at least {minimum} eligible completed bars; found {len(clean)}")

    costs = cost_model or {}
    spread_bps = _finite(costs.get("spread_bps", 0), "spread_bps", minimum=0, maximum=1000)
    commission_bps = _finite(costs.get("commission_bps_per_side", 0), "commission_bps_per_side", minimum=0, maximum=1000)
    slippage_bps = _finite(costs.get("slippage_bps_per_side", 0), "slippage_bps_per_side", minimum=0, maximum=1000)
    closes = [row["close"] for row in clean]

    indicator_values: dict[str, Any]
    direction = "WAIT"
    reason: str
    if strategy_id == "ema_trend":
        fast_values = ema(closes, int(config["fast_period"]))
        slow_values = ema(closes, int(config["slow_period"]))
        fast_now, fast_prev = fast_values[-1], fast_values[-2]
        slow_now, slow_prev = slow_values[-1], slow_values[-2]
        if fast_now > slow_now and fast_prev <= slow_prev:
            direction = "LONG"
            reason = "Fast EMA crossed above slow EMA on the latest completed bar."
        elif fast_now < slow_now and fast_prev >= slow_prev:
            direction = "SHORT"
            reason = "Fast EMA crossed below slow EMA on the latest completed bar."
        else:
            reason = "No new EMA crossover on the latest completed bar."
        indicator_values = {
            "fast_ema": round(float(fast_now), 10), "slow_ema": round(float(slow_now), 10),
            "previous_fast_ema": round(float(fast_prev), 10), "previous_slow_ema": round(float(slow_prev), 10),
        }
    else:
        rsi_values = rsi_series(closes, int(config["rsi_period"]))
        value = rsi_values[-1]
        if value is not None and value <= float(config["oversold"]):
            direction = "LONG"
            reason = f"RSI {value:.3f} is at or below the oversold threshold."
        elif value is not None and value >= float(config["overbought"]):
            direction = "SHORT"
            reason = f"RSI {value:.3f} is at or above the overbought threshold."
        else:
            reason = "RSI is between the configured thresholds; remain flat."
        indicator_values = {"rsi": round(float(value), 6) if value is not None else None,
                            "oversold": config["oversold"], "overbought": config["overbought"]}

    strategy_version = f"{strategy_id}@{STRATEGIES[strategy_id]['version']}"
    config_material = {"strategy_id": strategy_id, "strategy_version": strategy_version, "parameters": config}
    config_hash = hashlib.sha256(json.dumps(config_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    bar_material = [{"bar_id": row["bar_id"], "timestamp": row["timestamp"],
                     "available_at": row["available_at"], "close": row["close"]} for row in clean]
    bar_snapshot_hash = hashlib.sha256(json.dumps(bar_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    identity = {"symbol": normalized_symbol, "timeframe": timeframe, "strategy": strategy_version,
                "decision_time": cutoff.isoformat(), "config_hash": config_hash,
                "bar_snapshot_hash": bar_snapshot_hash, "direction": direction}
    decision_id = "alg-" + hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:32]
    reference_price = float(clean[-1]["close"])
    stop_pct = float(config["stop_loss_pct"]) / 100.0
    target_pct = float(config["take_profit_pct"]) / 100.0
    stop_price = reference_price * (1 - stop_pct if direction == "LONG" else 1 + stop_pct) if direction != "WAIT" else None
    target_price = reference_price * (1 + target_pct if direction == "LONG" else 1 - target_pct) if direction != "WAIT" else None

    return {
        "decision_id": decision_id,
        "engine_version": ENGINE_VERSION,
        "strategy_id": strategy_id,
        "strategy_version": strategy_version,
        "symbol": normalized_symbol,
        "timeframe": timeframe,
        "decision": direction,
        "reason": reason,
        "indicator_values": indicator_values,
        "reference_price": reference_price,
        "stop_loss_price": round(stop_price, 10) if stop_price is not None else None,
        "take_profit_price": round(target_price, 10) if target_price is not None else None,
        "bars_used": len(clean),
        "latest_bar_close_time": clean[-1]["timestamp"],
        "latest_bar_available_at": clean[-1]["available_at"],
        "decision_time": cutoff.isoformat(),
        "data_cutoff_time": cutoff.isoformat(),
        "bar_snapshot_sha256": bar_snapshot_hash,
        "configuration_sha256": config_hash,
        "cost_model": {
            "spread_bps": spread_bps,
            "commission_bps_per_side": commission_bps,
            "slippage_bps_per_side": slippage_bps,
            "estimated_round_trip_cost_bps": round(spread_bps + 2 * (commission_bps + slippage_bps), 6),
            "costs_are_execution_assumptions": True,
        },
        "execution": "NOT_SUBMITTED",
        "risk_review_required": direction != "WAIT",
        "status": "DECISION_READY",
        "live_trading_enabled": False,
    }
