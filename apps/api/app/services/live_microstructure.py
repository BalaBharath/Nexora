"""Fast, read-only quote microstructure features from captured MT5 ticks.

These are quote-update diagnostics, not exchange trade flow, true volume,
order-book imbalance, a forecast, or an execution instruction.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from statistics import mean, pstdev
from typing import Any

from ..core import config
from ..core.database import db_session
from .live_market_data import live_market_service


def calculate_quote_microstructure(
    rows: list[dict[str, Any]], now_ms: int, window_seconds: int
) -> dict[str, Any]:
    ordered = sorted(rows, key=lambda row: int(row.get("event_ts_ms") or 0))
    valid: list[dict[str, float | int]] = []
    invalid_count = 0
    future_count = 0
    for row in ordered:
        try:
            bid = float(row["bid"])
            ask = float(row["ask"])
            event_ms = int(row["event_ts_ms"])
            if event_ms > now_ms + 5000:
                invalid_count += 1
                future_count += 1
                continue
            if (row.get("quality_status") != "VALID" or not math.isfinite(bid)
                    or not math.isfinite(ask) or bid <= 0 or ask < bid or event_ms <= 0):
                invalid_count += 1
                continue
            valid.append({
                "event_ts_ms": event_ms,
                "bid": bid,
                "ask": ask,
                "mid": (bid + ask) / 2.0,
                "spread": ask - bid,
            })
        except (KeyError, TypeError, ValueError, OverflowError):
            invalid_count += 1

    if not valid:
        return {
            "state": "FUTURE_TIMESTAMP" if future_count else "NO_VALID_QUOTES",
            "valid_tick_count": 0,
            "invalid_tick_count": invalid_count,
            "future_tick_count": future_count,
        }

    mids = [float(item["mid"]) for item in valid]
    spreads_bps = [
        float(item["spread"]) / float(item["mid"]) * 10_000
        for item in valid if float(item["mid"]) > 0
    ]
    changes_bps: list[float] = []
    up = down = flat = 0
    for before, after in zip(mids[:-1], mids[1:]):
        change = (after / before - 1.0) * 10_000 if before > 0 else 0.0
        changes_bps.append(change)
        if change > 0:
            up += 1
        elif change < 0:
            down += 1
        else:
            flat += 1

    event_times = [int(item["event_ts_ms"]) for item in valid]
    gaps = [max(0, right - left) for left, right in zip(event_times[:-1], event_times[1:])]
    last = valid[-1]
    age = (now_ms - int(last["event_ts_ms"])) / 1000
    direction_count = up + down
    first_mid, last_mid = mids[0], mids[-1]
    mean_mid = mean(mids)
    return {
        "state": (
            "FUTURE_TIMESTAMP" if future_count or age < -5
            else "READY" if len(valid) >= 2 and age <= max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS))
            else "STALE" if age > max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS))
            else "WARMING_UP"
        ),
        "window_seconds": window_seconds,
        "valid_tick_count": len(valid),
        "invalid_tick_count": invalid_count,
        "future_tick_count": future_count,
        "updates_per_minute": round(len(valid) * 60 / max(1, window_seconds), 2),
        "net_change_bps": round((last_mid / first_mid - 1.0) * 10_000, 3) if first_mid > 0 else None,
        "range_bps": round((max(mids) - min(mids)) / mean_mid * 10_000, 3) if mean_mid > 0 else None,
        "realized_volatility_bps": round(pstdev(changes_bps), 4) if len(changes_bps) >= 2 else None,
        "uptick_count": up,
        "downtick_count": down,
        "unchanged_count": flat,
        "directional_quote_imbalance": round((up - down) / direction_count, 4) if direction_count else 0.0,
        "current_spread_bps": round(spreads_bps[-1], 3) if spreads_bps else None,
        "mean_spread_bps": round(mean(spreads_bps), 3) if spreads_bps else None,
        "max_observed_gap_seconds": round(max(gaps) / 1000, 3) if gaps else None,
        "quote_age_seconds": round(age, 3),
        "first_mid": first_mid,
        "last_mid": last_mid,
        "last_quote": {
            "bid": float(last["bid"]),
            "ask": float(last["ask"]),
            "event_time": datetime.fromtimestamp(
                int(last["event_ts_ms"]) / 1000, tz=timezone.utc
            ).isoformat(),
        },
    }


class LiveMicrostructureService:
    def snapshot(self, window_seconds: int = 300) -> dict[str, Any]:
        window = max(30, min(int(window_seconds), 900))
        now = datetime.now(timezone.utc)
        now_ms = int(now.timestamp() * 1000)
        with live_market_service._lock:
            provider = live_market_service._provider
            connected = provider is not None and live_market_service._connected_at is not None
            provider_id = str(provider.provider_id) if connected else None
            broker_label = live_market_service._broker_label or None

        items: list[dict[str, Any]] = []
        if connected and provider_id and broker_label:
            with db_session() as conn:
                tables = {row["name"] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )}
                has_ticks = "live_ticks" in tables
                for symbol in config.MT5_SYMBOL_MAP:
                    rows = []
                    if has_ticks:
                        rows = conn.execute(
                        """SELECT event_ts_ms,bid,ask,quality_status
                           FROM live_ticks
                           WHERE provider_id=? AND broker_label=? AND symbol=? AND event_ts_ms>=?
                           ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 3000""",
                            (provider_id, broker_label, symbol, now_ms - window * 1000),
                        ).fetchall()
                    metrics = calculate_quote_microstructure(
                        [dict(row) for row in reversed(rows)], now_ms, window
                    )
                    items.append({
                        "symbol": symbol,
                        "provider_id": provider_id,
                        "broker_label": broker_label,
                        **metrics,
                    })
        else:
            items = [
                {
                    "symbol": symbol,
                    "provider_id": None,
                    "broker_label": None,
                    "state": "DISCONNECTED",
                    "window_seconds": window,
                    "valid_tick_count": 0,
                    "invalid_tick_count": 0,
                    "updates_per_minute": 0,
                    "net_change_bps": None,
                    "range_bps": None,
                    "realized_volatility_bps": None,
                    "uptick_count": 0,
                    "downtick_count": 0,
                    "unchanged_count": 0,
                    "directional_quote_imbalance": None,
                    "current_spread_bps": None,
                    "mean_spread_bps": None,
                    "max_observed_gap_seconds": None,
                    "quote_age_seconds": None,
                    "first_mid": None,
                    "last_mid": None,
                    "last_quote": None,
                }
                for symbol in config.MT5_SYMBOL_MAP
            ]

        ready = sum(item.get("state") == "READY" for item in items)
        return {
            "computed_at": now.isoformat(),
            "window_seconds": window,
            "provider_id": provider_id,
            "broker_label": broker_label,
            "active_adapter_connected": bool(connected),
            "ready_pairs": ready,
            "total_pairs": len(items),
            "items": items,
            "interpretation": (
                "Direction counts compare consecutive valid midpoint quote updates. They are not buyer/seller "
                "trade flow, traded volume, order-book imbalance, or a probability of future direction. "
                "The feed is broker-specific MT5 polling data and may omit updates between polls."
            ),
            "live_trading_enabled": False,
        }


live_microstructure_service = LiveMicrostructureService()
