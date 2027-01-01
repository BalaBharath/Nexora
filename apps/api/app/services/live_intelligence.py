"""Read-only features, regime heuristics and strategy research over recorded MT5 bars.

This module never submits paper or broker orders. Signals are research candidates,
not forecasts, probabilities, recommendations or validated strategies.
"""
from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone
from typing import Any

from ..core import config
from ..core.database import db_session
from .live_market_data import live_market_service

TIMEFRAME_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}
MIN_FEATURE_BARS = 50


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _std(values: list[float]) -> float | None:
    return statistics.pstdev(values) if len(values) >= 2 else None


def _ema(values: list[float], period: int) -> float | None:
    if not values:
        return None
    alpha = 2.0 / (period + 1.0)
    current = float(values[0])
    for value in values[1:]:
        current = alpha * float(value) + (1.0 - alpha) * current
    return current


def _rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) < period + 1:
        return None
    changes = [b - a for a, b in zip(values[:-1], values[1:])]
    gains = [max(0.0, x) for x in changes]
    losses = [max(0.0, -x) for x in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(changes)):
        avg_gain = ((period - 1) * avg_gain + gains[i]) / period
        avg_loss = ((period - 1) * avg_loss + losses[i]) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def _atr(bars: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(bars) < period + 1:
        return None
    ranges: list[float] = []
    for previous, current in zip(bars[:-1], bars[1:]):
        ranges.append(max(
            float(current["high"]) - float(current["low"]),
            abs(float(current["high"]) - float(previous["close"])),
            abs(float(current["low"]) - float(previous["close"])),
        ))
    value = sum(ranges[:period]) / period
    for item in ranges[period:]:
        value = ((period - 1) * value + item) / period
    return value


def compute_live_features(source_bars: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate transparent price/volatility/spread features from completed bars."""
    bars = sorted(source_bars, key=lambda row: int(row.get("bar_open_ms") or 0))
    if not bars:
        return {"status": "NO_DATA", "bar_count": 0}

    clean: list[dict[str, Any]] = []
    for row in bars:
        values = {key: _finite(row.get(key)) for key in ("open", "high", "low", "close", "mean_spread")}
        if any(values[key] is None for key in ("open", "high", "low", "close")):
            continue
        if values["close"] <= 0 or values["low"] <= 0 or values["high"] < values["low"]:
            continue
        clean.append({**row, **values})

    if not clean:
        return {"status": "INVALID_DATA", "bar_count": 0}

    closes = [float(row["close"]) for row in clean]
    returns = [(closes[i] / closes[i - 1] - 1.0) * 10_000 for i in range(1, len(closes))]
    log_returns = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    ret = lambda period: ((closes[-1] / closes[-1 - period]) - 1.0) * 10_000 if len(closes) > period else None
    atr14 = _atr(clean, 14)
    ema20, ema50 = _ema(closes[-200:], 20), _ema(closes[-200:], 50)
    window = closes[-21:]
    path_length = sum(abs(b - a) for a, b in zip(window[:-1], window[1:]))
    efficiency = abs(window[-1] - window[0]) / path_length if len(window) >= 2 and path_length > 0 else 0.0
    spread_values = [float(row["mean_spread"]) for row in clean[-20:] if _finite(row.get("mean_spread")) is not None]
    mean_spread = _mean(spread_values)
    realized_vol = (_std(log_returns[-20:]) or 0.0) * 10_000 if len(log_returns) >= 2 else None
    close = closes[-1]
    status = "READY" if len(clean) >= MIN_FEATURE_BARS else "WARMING_UP"

    return {
        "status": status,
        "bar_count": len(clean),
        "minimum_bars_required": MIN_FEATURE_BARS,
        "last_close": close,
        "ema20": ema20,
        "ema50": ema50,
        "rsi14": _rsi(closes, 14),
        "atr14": atr14,
        "atr14_bps": atr14 / close * 10_000 if atr14 is not None else None,
        "return_1_bps": ret(1),
        "return_5_bps": ret(5),
        "return_20_bps": ret(20),
        "realized_volatility_20_bps": realized_vol,
        "trend_efficiency_20": efficiency,
        "mean_spread": mean_spread,
        "mean_spread_bps": mean_spread / close * 10_000 if mean_spread is not None else None,
        "spread_to_atr": mean_spread / atr14 if mean_spread is not None and atr14 and atr14 > 0 else None,
        "last_bar_open_time": clean[-1].get("bar_open_time"),
        "last_bar_close_time": clean[-1].get("bar_close_time"),
        "tick_count_latest_bar": int(clean[-1].get("tick_count") or 0),
        "source_provider_id": clean[-1].get("provider_id"),
        "source_broker_label": clean[-1].get("broker_label"),
    }


def classify_live_regime(source_bars: list[dict[str, Any]], features: dict[str, Any]) -> dict[str, Any]:
    """Rule-based, interpretable regime label. Strength is not a probability."""
    bars = sorted(source_bars, key=lambda row: int(row.get("bar_open_ms") or 0))
    if features.get("status") != "READY":
        return {"regime": "INSUFFICIENT_DATA", "rule_strength": None,
                "explanation": f"Need at least {MIN_FEATURE_BARS} structurally valid completed bars."}

    closes = [float(row["close"]) for row in bars if _finite(row.get("close")) is not None and float(row["close"]) > 0]
    returns = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    rolling_vols = []
    for end in range(20, len(returns) + 1):
        sample = returns[end - 20:end]
        if len(sample) >= 2:
            rolling_vols.append((statistics.pstdev(sample) or 0.0) * 10_000)
    current_vol = features.get("realized_volatility_20_bps")
    baseline_vol = statistics.median(rolling_vols[-50:]) if rolling_vols else None
    if current_vol is not None and baseline_vol is not None and baseline_vol > 0 and current_vol >= baseline_vol * 1.5:
        return {"regime": "HIGH_VOLATILITY", "rule_strength": round(min(1.0, current_vol / (baseline_vol * 2.5)), 4),
                "explanation": "Recent 20-bar realised volatility is at least 1.5× its rolling median baseline."}

    efficiency = float(features.get("trend_efficiency_20") or 0.0)
    ema20, ema50 = features.get("ema20"), features.get("ema50")
    momentum = features.get("return_20_bps")
    if efficiency >= 0.35 and ema20 is not None and ema50 is not None and momentum is not None:
        if ema20 > ema50 and momentum > 0:
            return {"regime": "TRENDING_UP", "rule_strength": round(min(1.0, efficiency), 4),
                    "explanation": "Directional efficiency, EMA ordering and 20-bar return agree to the upside."}
        if ema20 < ema50 and momentum < 0:
            return {"regime": "TRENDING_DOWN", "rule_strength": round(min(1.0, efficiency), 4),
                    "explanation": "Directional efficiency, EMA ordering and 20-bar return agree to the downside."}
    if efficiency <= 0.20:
        return {"regime": "RANGING", "rule_strength": round(1.0 - efficiency / 0.20, 4),
                "explanation": "The 20-bar net move is small relative to the total path travelled."}
    return {"regime": "TRANSITIONAL", "rule_strength": round(max(0.0, 1.0 - abs(efficiency - 0.275) / 0.275), 4),
            "explanation": "Trend and range rules do not agree strongly; the classifier abstains from a directional label."}


def generate_strategy_candidates(
    symbol: str, timeframe: str, bars: list[dict[str, Any]],
    features: dict[str, Any], regime: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate deterministic research-only candidates from the latest completed bar."""
    if features.get("status") != "READY" or len(bars) < MIN_FEATURE_BARS:
        return []
    rows = sorted(bars, key=lambda row: int(row.get("bar_open_ms") or 0))
    latest = rows[-1]
    close = float(latest["close"])
    ema20, ema50 = features.get("ema20"), features.get("ema50")
    momentum5 = features.get("return_5_bps")
    atr_bps = features.get("atr14_bps") or 0.0
    strength = lambda raw: round(max(0.0, min(1.0, float(raw))), 4)
    candidates: list[dict[str, Any]] = []

    def add(strategy_id: str, direction: str, raw_strength: float, reason: str) -> None:
        candidates.append({
            "candidate_id": f"{symbol}:{timeframe}:{strategy_id}:{latest.get('bar_close_time')}",
            "symbol": symbol, "timeframe": timeframe, "strategy_id": strategy_id,
            "direction": direction, "signal_strength": strength(raw_strength),
            "regime": regime.get("regime"), "bar_close_time": latest.get("bar_close_time"),
            "reason": reason, "status": "RESEARCH_ONLY",
            "execution": "NOT_CONNECTED_TO_PAPER_ORDERS",
        })

    regime_name = regime.get("regime")
    if regime_name == "TRENDING_UP" and ema20 is not None and ema50 is not None and ema20 > ema50 and momentum5 is not None and momentum5 > 0:
        add("trend_continuation", "LONG", abs(float(features.get("return_20_bps") or 0.0)) / max(atr_bps * 1.5, 1e-9),
            "Uptrend regime, EMA20 above EMA50 and positive 5-bar momentum.")
    elif regime_name == "TRENDING_DOWN" and ema20 is not None and ema50 is not None and ema20 < ema50 and momentum5 is not None and momentum5 < 0:
        add("trend_continuation", "SHORT", abs(float(features.get("return_20_bps") or 0.0)) / max(atr_bps * 1.5, 1e-9),
            "Downtrend regime, EMA20 below EMA50 and negative 5-bar momentum.")

    rsi = features.get("rsi14")
    if regime_name == "RANGING" and rsi is not None and rsi <= 30:
        add("range_mean_reversion", "LONG", (30.0 - float(rsi)) / 30.0,
            "Ranging regime with RSI14 at or below the 30 research threshold.")
    elif regime_name == "RANGING" and rsi is not None and rsi >= 70:
        add("range_mean_reversion", "SHORT", (float(rsi) - 70.0) / 30.0,
            "Ranging regime with RSI14 at or above the 70 research threshold.")

    if len(rows) >= 21:
        prior = rows[-21:-1]  # Exclude the current completed bar to avoid look-ahead.
        prior_high = max(float(row["high"]) for row in prior)
        prior_low = min(float(row["low"]) for row in prior)
        if close > prior_high:
            add("range_breakout", "LONG", (close - prior_high) / max((features.get("atr14") or 0.0), 1e-12),
                "Latest completed close exceeded the prior 20-bar high; current bar excluded from the range.")
        elif close < prior_low:
            add("range_breakout", "SHORT", (prior_low - close) / max((features.get("atr14") or 0.0), 1e-12),
                "Latest completed close fell below the prior 20-bar low; current bar excluded from the range.")

    return candidates


class LiveIntelligenceService:
    def _active_source(self) -> tuple[str, str] | None:
        with live_market_service._lock:
            provider = live_market_service._provider
            if provider is None or not live_market_service._connected_at:
                return None
            return str(provider.provider_id), live_market_service._broker_label or "Unknown broker"

    def paper_readiness(self, symbol: str) -> dict[str, Any]:
        normalized = symbol.upper().replace("/", "").strip()
        if normalized not in config.MT5_SYMBOL_MAP:
            raise ValueError(f"Unsupported active Forex pair: {normalized}")
        source = self._active_source()
        from .live_tick_recorder import live_tick_recorder
        recorder = live_tick_recorder.status()
        latest = None
        if source is not None:
            with db_session() as conn:
                latest = conn.execute(
                    """SELECT tick_id,event_time,event_ts_ms,bid,ask,quality_status,provider_id,broker_label
                       FROM live_ticks WHERE symbol=? AND provider_id=? AND broker_label=?
                       ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 1""",
                    (normalized, source[0], source[1]),
                ).fetchone()
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        quote = None
        reason = "Connect the MT5 quote bridge before opening live paper fills."
        fresh = False
        if latest is not None:
            age = (now_ms - int(latest["event_ts_ms"])) / 1000
            valid = (latest["quality_status"] == "VALID" and latest["bid"] is not None
                     and latest["ask"] is not None and float(latest["bid"]) > 0
                     and float(latest["ask"]) >= float(latest["bid"]))
            fresh = valid and -5 <= age <= max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS))
            quote = {
                "tick_id": latest["tick_id"], "event_time": latest["event_time"],
                "age_seconds": round(age, 3), "bid": float(latest["bid"]) if latest["bid"] is not None else None,
                "ask": float(latest["ask"]) if latest["ask"] is not None else None,
                "spread": float(latest["ask"] - latest["bid"]) if valid else None,
                "quality_status": latest["quality_status"],
            }
            if not valid:
                reason = "The latest recorded tick is not a valid two-sided quote."
            elif age < -5:
                reason = "The latest quote is future-dated after timestamp normalisation."
            elif age > max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS)):
                reason = f"The latest quote is stale ({age:.1f}s). Wait for a new MT5 tick."
            else:
                reason = "MT5 is connected and the selected pair has a fresh valid recorded quote."
        elif source is not None:
            reason = "MT5 is connected, but no tick has been recorded for this pair yet. Start the recorder."

        ready = source is not None and fresh
        recorder_item = next((item for item in recorder.get("items", []) if item.get("symbol") == normalized), None)
        return {
            "symbol": normalized,
            "ready": ready,
            "can_open_paper_fill": ready,
            "reason": reason,
            "adapter_connected": source is not None,
            "provider_id": source[0] if source else None,
            "broker_label": source[1] if source else None,
            "recorder_running": bool(recorder.get("running")),
            "recorder_feed_state": recorder_item.get("feed_state") if recorder_item else "NO_DATA",
            "recorder_cycles": recorder.get("cycles", 0),
            "quote": quote,
            "maximum_quote_age_seconds": int(config.MT5_MAX_QUOTE_AGE_SECONDS),
            "live_trading_enabled": False,
            "paper_only": True,
        }

    def snapshot(self, timeframe: str = "1m") -> dict[str, Any]:
        if timeframe not in TIMEFRAME_MS:
            raise ValueError(f"Unsupported timeframe: {timeframe}. Use {', '.join(TIMEFRAME_MS)}")
        active_source = self._active_source()
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        source = active_source
        with db_session() as conn:
            tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if source is None and "live_ticks" in tables:
                row = conn.execute("SELECT provider_id,broker_label FROM live_ticks ORDER BY observed_at DESC,rowid DESC LIMIT 1").fetchone()
                if row:
                    source = (str(row["provider_id"]), str(row["broker_label"]))
            results = []
            for symbol in config.MT5_SYMBOL_MAP:
                bars: list[dict[str, Any]] = []
                latest_tick = None
                if source and "live_tick_bars" in tables:
                    bars = [dict(row) for row in conn.execute(
                        """SELECT b.* FROM live_tick_bars b JOIN (
                             SELECT bar_open_ms,MAX(revision) AS revision FROM live_tick_bars
                             WHERE provider_id=? AND broker_label=? AND symbol=? AND timeframe=?
                             GROUP BY bar_open_ms
                           ) latest ON latest.bar_open_ms=b.bar_open_ms AND latest.revision=b.revision
                         WHERE b.provider_id=? AND b.broker_label=? AND b.symbol=? AND b.timeframe=?
                         ORDER BY b.bar_open_ms DESC LIMIT 121""",
                        (source[0], source[1], symbol, timeframe, source[0], source[1], symbol, timeframe),
                    ).fetchall()]
                    bars.reverse()
                if source and "live_ticks" in tables:
                    latest_tick = conn.execute(
                        """SELECT tick_id,event_time,event_ts_ms,bid,ask,quality_status
                           FROM live_ticks WHERE provider_id=? AND broker_label=? AND symbol=?
                           ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 1""",
                        (source[0], source[1], symbol),
                    ).fetchone()

                features = compute_live_features(bars)
                regime = classify_live_regime(bars, features)
                quote_age = None
                quote_valid = False
                quote = None
                if latest_tick is not None:
                    quote_age = (now_ms - int(latest_tick["event_ts_ms"])) / 1000
                    quote_valid = (
                        latest_tick["quality_status"] == "VALID" and latest_tick["bid"] is not None
                        and latest_tick["ask"] is not None and float(latest_tick["bid"]) > 0
                        and float(latest_tick["ask"]) >= float(latest_tick["bid"])
                        and -5 <= quote_age <= max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS))
                    )
                    quote = {"event_time": latest_tick["event_time"], "age_seconds": round(quote_age, 3),
                             "bid": latest_tick["bid"], "ask": latest_tick["ask"],
                             "quality_status": latest_tick["quality_status"]}
                bar_age = None
                if bars:
                    close_ms = int(bars[-1].get("bar_open_ms") or 0) + TIMEFRAME_MS[timeframe]
                    bar_age = max(0.0, (now_ms - close_ms) / 1000)
                live_source_ok = active_source is not None and source == active_source and quote_valid
                data_ready = (live_source_ok and features.get("status") == "READY" and bar_age is not None
                              and bar_age <= (TIMEFRAME_MS[timeframe] / 1000) * 3)
                candidates = generate_strategy_candidates(symbol, timeframe, bars, features, regime) if data_ready else []
                if not live_source_ok:
                    data_state = "LIVE_FEED_NOT_READY"
                    block_reason = "Connect MT5 and wait for a fresh valid tick from the active broker source."
                elif features.get("status") != "READY":
                    data_state = "WARMING_UP"
                    block_reason = f"Only {features.get('bar_count', 0)} completed bars; {MIN_FEATURE_BARS} are required."
                elif bar_age is None or bar_age > (TIMEFRAME_MS[timeframe] / 1000) * 3:
                    data_state = "STALE_BARS"
                    block_reason = "The last completed bar is too old for this live research view."
                else:
                    data_state = "READY"
                    block_reason = None

                results.append({
                    "symbol": symbol,
                    "provider_id": source[0] if source else None,
                    "broker_label": source[1] if source else None,
                    "active_source_connected": bool(active_source and source == active_source),
                    "data_state": data_state,
                    "block_reason": block_reason,
                    "last_quote": quote,
                    "last_bar_age_seconds": round(bar_age, 1) if bar_age is not None else None,
                    "features": features,
                    "regime": regime,
                    "candidates": candidates,
                })

        ranked = [candidate for item in results for candidate in item["candidates"]]
        ranked.sort(key=lambda item: item["signal_strength"], reverse=True)
        for index, item in enumerate(ranked, start=1):
            item["rank"] = index
        return {
            "timeframe": timeframe,
            "computed_at": datetime.now(timezone.utc).isoformat(),
            "source_provider_id": source[0] if source else None,
            "source_broker_label": source[1] if source else None,
            "active_adapter_connected": active_source is not None,
            "minimum_bars_required": MIN_FEATURE_BARS,
            "candidate_count": len(ranked),
            "ranking_basis": "rule-strength heuristic only; not expected return, probability or profitability",
            "items": results,
            "ranked_candidates": ranked,
            "live_trading_enabled": False,
        }


live_intelligence_service = LiveIntelligenceService()
