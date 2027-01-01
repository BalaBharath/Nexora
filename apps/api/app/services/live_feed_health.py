"""Read-only operational health for Nexora's active MT5 quote recorder.

This module inspects the already-recorded broker stream. It does not connect to
MT5, request data, alter tick rows, or submit orders.
"""
from __future__ import annotations

from datetime import datetime, timezone
from statistics import median
from typing import Any

from ..core import config
from ..core.database import db_session
from .live_market_data import live_market_service
from .live_tick_recorder import live_tick_recorder


def _utc_now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def _age_seconds(value: str | None, now: datetime) -> float | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return round((now - parsed.astimezone(timezone.utc)).total_seconds(), 3)
    except (TypeError, ValueError, OverflowError):
        return None


class LiveFeedHealthService:
    def snapshot(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        now_ms = int(now.timestamp() * 1000)

        # Inspect in-memory worker state and existing SQLite tables without
        # calling status helpers that may create missing schema objects.
        with live_tick_recorder._lock:
            thread = live_tick_recorder._thread
            recorder_running = bool(
                thread is not None and thread.is_alive() and not live_tick_recorder._stop.is_set()
            )
        with live_market_service._lock:
            provider = live_market_service._provider
            connected = provider is not None and live_market_service._connected_at is not None
            provider_id = str(provider.provider_id) if connected else None
            broker_label = live_market_service._broker_label or None

        source = (provider_id, broker_label) if provider_id and broker_label else None
        items: list[dict[str, Any]] = []
        fresh_count = 0

        with db_session() as conn:
            tables = {row["name"] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            has_ticks = "live_ticks" in tables
            has_state = "live_tick_recorder_state" in tables
            for symbol in config.MT5_SYMBOL_MAP:
                item = {}
                latest = None
                recent_rows: list[Any] = []
                counts = {"ticks_60s": 0, "ticks_5m": 0, "invalid_5m": 0}
                if source and has_ticks:
                    latest = conn.execute(
                        """SELECT tick_id,event_ts_ms,event_time,bid,ask,quality_status
                           FROM live_ticks
                           WHERE provider_id=? AND broker_label=? AND symbol=?
                           ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 1""",
                        (source[0], source[1], symbol),
                    ).fetchone()
                    recent_rows = conn.execute(
                        """SELECT event_ts_ms,bid,ask,quality_status
                           FROM live_ticks
                           WHERE provider_id=? AND broker_label=? AND symbol=?
                             AND event_ts_ms>=?
                           ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 250""",
                        (source[0], source[1], symbol, now_ms - 300_000),
                    ).fetchall()
                    aggregate = conn.execute(
                        """SELECT
                             SUM(CASE WHEN event_ts_ms>=? THEN 1 ELSE 0 END) AS ticks_60s,
                             COUNT(*) AS ticks_5m,
                             SUM(CASE WHEN quality_status!='VALID' THEN 1 ELSE 0 END) AS invalid_5m
                           FROM live_ticks
                           WHERE provider_id=? AND broker_label=? AND symbol=? AND event_ts_ms>=?""",
                        (now_ms - 60_000, source[0], source[1], symbol, now_ms - 300_000),
                    ).fetchone()
                    counts = {key: int(aggregate[key] or 0) for key in counts}
                state_row = None
                if source and has_state:
                    state_row = conn.execute(
                        """SELECT last_poll_at,last_inserted_count,last_error
                           FROM live_tick_recorder_state
                           WHERE provider_id=? AND broker_label=? AND symbol=?""",
                        (source[0], source[1], symbol),
                    ).fetchone()
                if state_row is not None:
                    item = dict(state_row)

                quote = None
                quote_age = None
                spread_bps = None
                quote_valid = False
                if latest is not None:
                    quote_age = (now_ms - int(latest["event_ts_ms"])) / 1000
                    bid = float(latest["bid"]) if latest["bid"] is not None else None
                    ask = float(latest["ask"]) if latest["ask"] is not None else None
                    quote_valid = (
                        latest["quality_status"] == "VALID"
                        and bid is not None and ask is not None
                        and bid > 0 and ask >= bid
                        and -5 <= quote_age <= max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS))
                    )
                    if bid is not None and ask is not None and bid > 0 and ask >= bid:
                        mid = (bid + ask) / 2.0
                        spread_bps = ((ask - bid) / mid * 10_000) if mid > 0 else None
                    quote = {
                        "tick_id": latest["tick_id"],
                        "event_time": latest["event_time"],
                        "bid": bid,
                        "ask": ask,
                        "spread_bps": round(spread_bps, 3) if spread_bps is not None else None,
                        "quality_status": latest["quality_status"],
                    }

                valid_times = sorted({
                    int(row["event_ts_ms"]) for row in recent_rows
                    if row["quality_status"] == "VALID" and row["event_ts_ms"] is not None
                })
                gaps_ms = [right - left for left, right in zip(valid_times[:-1], valid_times[1:])]
                last_poll_age = _age_seconds(item.get("last_poll_at"), now)

                if not connected:
                    feed_state = "DISCONNECTED"
                    reason = "Connect the MT5 quote bridge."
                elif not recorder_running:
                    feed_state = "RECORDER_STOPPED"
                    reason = "MT5 is connected, but continuous tick recording is stopped."
                elif latest is None:
                    feed_state = "NO_DATA"
                    reason = "No tick has been recorded for this pair from the active broker."
                elif quote_age is not None and quote_age < -5:
                    feed_state = "FUTURE_TIMESTAMP"
                    reason = "The latest tick is future-dated after timestamp normalization."
                elif quote_age is not None and quote_age > max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS)):
                    feed_state = "STALE_OR_MARKET_CLOSED"
                    reason = "No sufficiently recent quote update; check market hours and provider connectivity."
                elif latest["quality_status"] != "VALID" or not quote_valid:
                    feed_state = "INVALID_LATEST_QUOTE"
                    reason = "The latest recorded row is not a valid fresh two-sided quote."
                else:
                    feed_state = "FRESH"
                    reason = "Latest recorded quote passes freshness and two-sided price checks."
                    fresh_count += 1

                items.append({
                    "symbol": symbol,
                    "source_symbol": config.MT5_SYMBOL_MAP[symbol],
                    "feed_state": feed_state,
                    "reason": reason,
                    "tick_age_seconds": round(quote_age, 3) if quote_age is not None else None,
                    "last_poll_age_seconds": last_poll_age,
                    "last_poll_at": item.get("last_poll_at"),
                    "ticks_last_60s": counts["ticks_60s"],
                    "ticks_last_5m": counts["ticks_5m"],
                    "invalid_ticks_last_5m": counts["invalid_5m"],
                    "median_tick_gap_ms": round(median(gaps_ms), 1) if gaps_ms else None,
                    "max_tick_gap_ms": max(gaps_ms) if gaps_ms else None,
                    "last_inserted_count": int(item.get("last_inserted_count") or 0),
                    "last_error": item.get("last_error"),
                    "spread_bps": round(spread_bps, 3) if spread_bps is not None else None,
                    "quote": quote,
                })

        if not connected:
            overall = "DISCONNECTED"
        elif not recorder_running:
            overall = "RECORDER_STOPPED"
        elif fresh_count == len(items):
            overall = "ALL_PAIRS_FRESH"
        elif fresh_count:
            overall = "PARTIAL_FEED"
        else:
            overall = "NO_FRESH_QUOTES"

        return {
            "overall_status": overall,
            "connected": connected,
            "recorder_running": recorder_running,
            "provider_id": provider_id,
            "broker_label": broker_label,
            "generated_at": now.isoformat(),
            "fresh_pairs": fresh_count,
            "total_pairs": len(items),
            "maximum_quote_age_seconds": int(config.MT5_MAX_QUOTE_AGE_SECONDS),
            "poll_interval_seconds": float(config.MT5_TICK_POLL_INTERVAL_SECONDS),
            "items": items,
            "interpretation": (
                "Freshness is based on the latest recorded broker quote, not on a consolidated Forex feed. "
                "A stale quote can mean a closed market, an inactive symbol, or a feed/terminal issue. "
                "Tick gaps describe observed quote updates; they are not proof that the provider omitted trades."
            ),
            "safety": {
                "network_requests": 0,
                "database_rows_written": 0,
                "archive_writes": 0,
                "live_trading_enabled": False,
            },
        }


live_feed_health_service = LiveFeedHealthService()
