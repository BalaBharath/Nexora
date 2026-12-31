"""Bounded MT5 tick-history poller with source-scoped append-only persistence.

This uses MT5's bounded copy_ticks_from history API. It is polling-based, not
an exchange-grade or guaranteed-lossless streaming connection.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from ..core import config
from ..core.database import db_session
from .live_market_data import live_market_service

RECORDER_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_ticks (
    tick_id TEXT PRIMARY KEY,
    tick_hash TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    broker_label TEXT NOT NULL,
    symbol TEXT NOT NULL,
    source_symbol TEXT NOT NULL,
    source_event_ts_ms INTEGER NOT NULL,
    source_event_time TEXT NOT NULL,
    server_utc_offset_seconds INTEGER NOT NULL,
    event_ts_ms INTEGER NOT NULL,
    event_time TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    bid REAL, ask REAL, last REAL, volume REAL, volume_real REAL,
    flags INTEGER NOT NULL DEFAULT 0,
    quality_status TEXT NOT NULL,
    UNIQUE(provider_id, broker_label, symbol, tick_hash)
);
CREATE INDEX IF NOT EXISTS idx_live_ticks_symbol_source_event
    ON live_ticks(provider_id, broker_label, symbol, event_ts_ms);
CREATE INDEX IF NOT EXISTS idx_live_ticks_observed
    ON live_ticks(observed_at);
CREATE TRIGGER IF NOT EXISTS live_ticks_no_update BEFORE UPDATE ON live_ticks
    BEGIN SELECT RAISE(ABORT, 'live_ticks are append-only'); END;
CREATE TRIGGER IF NOT EXISTS live_ticks_no_delete BEFORE DELETE ON live_ticks
    BEGIN SELECT RAISE(ABORT, 'live_ticks are append-only'); END;
CREATE TABLE IF NOT EXISTS live_tick_recorder_state (
    provider_id TEXT NOT NULL,
    broker_label TEXT NOT NULL,
    symbol TEXT NOT NULL,
    last_event_ts_ms INTEGER,
    last_poll_at TEXT,
    last_inserted_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    PRIMARY KEY(provider_id, broker_label, symbol)
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_tick(symbol: str, tick: dict[str, Any], source_symbol: str | None = None) -> str:
    fields = {
        "symbol": symbol,
        "source_symbol": source_symbol or symbol,
        "source_event_ts_ms": int(tick["source_event_ts_ms"]),
        "bid": tick.get("bid"), "ask": tick.get("ask"),
        "last": tick.get("last"), "volume": tick.get("volume"),
        "volume_real": tick.get("volume_real"), "flags": int(tick.get("flags") or 0),
    }
    raw = json.dumps(fields, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class LiveTickRecorder:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._started_at: str | None = None
        self._last_cycle_at: str | None = None
        self._last_error: str | None = None
        self._cycles = 0
        self._last_bar_build_monotonic = 0.0

    def _ensure_schema(self) -> None:
        with db_session() as conn:
            conn.executescript(RECORDER_SCHEMA)

    def start(self) -> dict[str, Any]:
        live_market_service._guard_configuration()
        if not live_market_service.status().get("connected"):
            raise RuntimeError("Connect MT5 before starting the continuous tick recorder.")
        self._ensure_schema()
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self.status()
            self._stop.clear()
            self._last_error = None
            self._started_at = _utc_now()
            self._thread = threading.Thread(
                target=self._run, name="nexora-mt5-tick-recorder", daemon=True
            )
            self._thread.start()
        return self.status()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            thread = self._thread
            self._stop.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        with self._lock:
            if thread is None or not thread.is_alive():
                self._thread = None
            return self.status()

    def _run(self) -> None:
        interval = float(config.MT5_TICK_POLL_INTERVAL_SECONDS)
        while not self._stop.is_set():
            try:
                result = self.poll_once()
                cycle_errors = result.get("errors") or {}
                self._last_error = "; ".join(
                    f"{symbol}: {message}" for symbol, message in sorted(cycle_errors.items())
                )[:1000] or None
            except Exception as exc:
                self._last_error = str(exc)[:1000]
                self._record_cycle_error(self._last_error)
            self._stop.wait(interval)
        with self._lock:
            self._thread = None

    def _record_cycle_error(self, message: str) -> None:
        self._ensure_schema()
        stamp = _utc_now()
        with live_market_service._lock:
            provider = live_market_service._provider
            provider_id = str(getattr(provider, "provider_id", "mt5_broker_terminal"))
            broker_label = live_market_service._broker_label or "Unknown broker"
        with db_session() as conn:
            for symbol in config.MT5_SYMBOL_MAP:
                conn.execute(
                    """INSERT INTO live_tick_recorder_state
                       (provider_id,broker_label,symbol,last_poll_at,last_inserted_count,last_error)
                       VALUES(?,?,?,?,0,?)
                       ON CONFLICT(provider_id,broker_label,symbol) DO UPDATE SET
                       last_poll_at=excluded.last_poll_at,last_inserted_count=0,last_error=excluded.last_error""",
                    (provider_id, broker_label, symbol, stamp, message),
                )

    def poll_once(self) -> dict[str, Any]:
        """Execute one bounded poll cycle; exposed for deterministic tests."""
        self._ensure_schema()
        inserted_total = 0
        errors: dict[str, str] = {}
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        stamp = _utc_now()
        batch_size = max(1, min(int(config.MT5_TICK_BATCH_SIZE), 5000))
        overlap_ms = max(0, min(int(config.MT5_TICK_OVERLAP_MS), 10000))
        bootstrap_ms = max(1, min(int(config.MT5_TICK_BOOTSTRAP_SECONDS), 60)) * 1000

        batches: dict[str, tuple[str, list[dict[str, Any]], str | None, int]] = {}
        # One broker identity owns its own cursor. A broker switch starts a new
        # source stream and cannot reuse the previous provider's watermark.
        with live_market_service._lock:
            provider = live_market_service._provider
            if provider is None or live_market_service._connected_at is None:
                raise RuntimeError("MT5 disconnected; reconnect the terminal before recording ticks.")
            provider_id = str(provider.provider_id)
            broker_label = live_market_service._broker_label or "Unknown broker"
            with db_session() as conn:
                cursors: dict[str, int] = {}
                for symbol in config.MT5_SYMBOL_MAP:
                    state = conn.execute(
                        """SELECT last_event_ts_ms FROM live_tick_recorder_state
                           WHERE provider_id=? AND broker_label=? AND symbol=?""",
                        (provider_id, broker_label, symbol),
                    ).fetchone()
                    cursors[symbol] = int(state["last_event_ts_ms"] or 0) if state else 0

            for symbol, source_symbol in config.MT5_SYMBOL_MAP.items():
                cursor = cursors[symbol]
                from_ms = max(0, cursor - overlap_ms) if cursor else max(0, now_ms - bootstrap_ms)
                try:
                    ticks = live_market_service.read_ticks_from(symbol, from_ms, batch_size)
                    batches[symbol] = (source_symbol, ticks, None, cursor)
                except Exception as exc:
                    batches[symbol] = (source_symbol, [], str(exc)[:500], cursor)

        # Persist the poll batch without holding the MT5 terminal lock.
        with db_session() as conn:
            for symbol, (source_symbol, ticks, error, cursor) in batches.items():
                if error:
                    errors[symbol] = error
                    conn.execute(
                        """INSERT INTO live_tick_recorder_state
                           (provider_id,broker_label,symbol,last_poll_at,last_inserted_count,last_error)
                           VALUES(?,?,?,?,0,?)
                           ON CONFLICT(provider_id,broker_label,symbol) DO UPDATE SET
                           last_poll_at=excluded.last_poll_at,last_inserted_count=0,last_error=excluded.last_error""",
                        (provider_id, broker_label, symbol, stamp, error),
                    )
                    continue

                inserted = 0
                max_event = cursor
                for tick in ticks:
                    source_ms = int(tick.get("source_event_ts_ms") or 0)
                    event_ms = int(tick.get("event_ts_ms") or 0)
                    if source_ms <= 0 or event_ms <= 0:
                        continue
                    # Do not advance the cursor from a materially future-dated row.
                    if event_ms <= now_ms + 5000:
                        max_event = max(max_event, event_ms)
                    tick_hash = _hash_tick(symbol, tick, source_symbol)
                    result = conn.execute(
                        """INSERT OR IGNORE INTO live_ticks
                        (tick_id,tick_hash,provider_id,broker_label,symbol,source_symbol,
                         source_event_ts_ms,source_event_time,server_utc_offset_seconds,
                         event_ts_ms,event_time,observed_at,bid,ask,last,volume,volume_real,flags,quality_status)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (str(uuid4()), tick_hash, provider_id, broker_label, symbol, source_symbol,
                         source_ms, tick.get("source_event_time") or "",
                         int(tick.get("server_utc_offset_seconds") or 0),
                         event_ms, tick.get("event_time") or "", stamp,
                         tick.get("bid"), tick.get("ask"), tick.get("last"),
                         tick.get("volume"), tick.get("volume_real"),
                         int(tick.get("flags") or 0), tick.get("quality_status", "UNAVAILABLE")),
                    )
                    inserted += max(0, result.rowcount)

                conn.execute(
                    """INSERT INTO live_tick_recorder_state
                    (provider_id,broker_label,symbol,last_event_ts_ms,last_poll_at,last_inserted_count,last_error)
                    VALUES(?,?,?,?,?,?,NULL)
                    ON CONFLICT(provider_id,broker_label,symbol) DO UPDATE SET
                    last_event_ts_ms=MAX(COALESCE(live_tick_recorder_state.last_event_ts_ms,0),
                                         COALESCE(excluded.last_event_ts_ms,0)),
                    last_poll_at=excluded.last_poll_at,
                    last_inserted_count=excluded.last_inserted_count,last_error=NULL""",
                    (provider_id, broker_label, symbol, max_event or None, stamp, inserted),
                )
                inserted_total += inserted

        self._last_cycle_at = stamp
        self._cycles += 1
        # Build only completed one-minute bars periodically; heavier periods are user-triggered.
        now_mono = time.monotonic()
        if now_mono - self._last_bar_build_monotonic >= 10.0:
            try:
                from .live_tick_bars import live_tick_bar_service
                live_tick_bar_service.build_bars(timeframe="1m", lookback_minutes=10)
                self._last_bar_build_monotonic = now_mono
            except Exception as exc:
                errors["bar_builder"] = str(exc)[:500]
        return {"inserted_ticks": inserted_total, "errors": errors, "cycle_at": stamp}

    def status(self) -> dict[str, Any]:
        self._ensure_schema()
        with self._lock:
            running = self._thread is not None and self._thread.is_alive() and not self._stop.is_set()
            started_at = self._started_at
            last_cycle_at = self._last_cycle_at
            last_error = self._last_error
            cycles = self._cycles
        with live_market_service._lock:
            provider = live_market_service._provider
            source_provider_id = str(provider.provider_id) if provider is not None else None
            source_broker_label = live_market_service._broker_label or None
        with db_session() as conn:
            if not source_provider_id or not source_broker_label:
                source = conn.execute(
                    """SELECT provider_id,broker_label FROM live_ticks
                       ORDER BY observed_at DESC LIMIT 1"""
                ).fetchone()
                if source is None:
                    source = conn.execute(
                        """SELECT provider_id,broker_label FROM live_tick_recorder_state
                           ORDER BY last_poll_at DESC LIMIT 1"""
                    ).fetchone()
                if source is not None:
                    source_provider_id = source["provider_id"]
                    source_broker_label = source["broker_label"]

            if source_provider_id and source_broker_label:
                totals = conn.execute(
                    """SELECT COUNT(*) AS tick_count,
                              SUM(CASE WHEN quality_status='VALID' THEN 1 ELSE 0 END) AS valid_count
                       FROM live_ticks WHERE provider_id=? AND broker_label=?""",
                    (source_provider_id, source_broker_label),
                ).fetchone()
            else:
                totals = {"tick_count": 0, "valid_count": 0}

            items = []
            for symbol in config.MT5_SYMBOL_MAP:
                state = None
                counts = {"tick_count": 0, "last_event_ts_ms": None}
                if source_provider_id and source_broker_label:
                    state = conn.execute(
                        """SELECT * FROM live_tick_recorder_state
                           WHERE provider_id=? AND broker_label=? AND symbol=?""",
                        (source_provider_id, source_broker_label, symbol),
                    ).fetchone()
                    counts = conn.execute(
                        """SELECT COUNT(*) AS tick_count,MAX(event_ts_ms) AS last_event_ts_ms
                           FROM live_ticks WHERE provider_id=? AND broker_label=? AND symbol=?""",
                        (source_provider_id, source_broker_label, symbol),
                    ).fetchone()
                last_event_ms = counts["last_event_ts_ms"]
                age_seconds = (
                    (int(datetime.now(timezone.utc).timestamp() * 1000) - int(last_event_ms)) / 1000
                    if last_event_ms is not None else None
                )
                if age_seconds is None:
                    feed_state = "NO_DATA"
                elif age_seconds < -5:
                    feed_state = "FUTURE_TIMESTAMP"
                elif age_seconds > max(1, int(config.MT5_MAX_QUOTE_AGE_SECONDS)):
                    feed_state = "STALE"
                else:
                    feed_state = "FRESH"
                last_event_time = (
                    datetime.fromtimestamp(int(last_event_ms) / 1000, timezone.utc).isoformat()
                    if last_event_ms is not None else None
                )
                items.append({
                    "symbol": symbol,
                    "tick_count": int(counts["tick_count"] or 0),
                    "last_event_time": last_event_time,
                    "last_event_age_seconds": round(age_seconds, 3) if age_seconds is not None else None,
                    "feed_state": feed_state,
                    "last_poll_at": state["last_poll_at"] if state else None,
                    "last_inserted_count": int(state["last_inserted_count"] or 0) if state else 0,
                    "last_error": state["last_error"] if state else None,
                })

        return {
            "running": running, "started_at": started_at, "last_cycle_at": last_cycle_at,
            "last_error": last_error, "cycles": cycles,
            "provider_id": source_provider_id, "broker_label": source_broker_label,
            "poll_interval_seconds": float(config.MT5_TICK_POLL_INTERVAL_SECONDS),
            "tick_batch_size_per_symbol": int(config.MT5_TICK_BATCH_SIZE),
            "tick_count": int(totals["tick_count"] or 0),
            "valid_tick_count": int(totals["valid_count"] or 0),
            "items": items,
            "note": "Polling-based retrieval of MT5 tick history; not a guaranteed lossless exchange stream. FRESH/STALE reflects the latest quote timestamp, not proof of missing ticks. Market closures can naturally produce stale states. Ticks are broker-specific and append-only.",
        }


live_tick_recorder = LiveTickRecorder()
