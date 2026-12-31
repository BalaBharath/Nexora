"""Read-only MT5 connection and append-only quote-snapshot persistence."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4

from ..core import config
from ..core.database import db_session
from ..providers.mt5_live import MetaTrader5QuoteProvider

LIVE_MARKET_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_quote_snapshots (
    row_id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    broker_label TEXT NOT NULL,
    symbol TEXT NOT NULL,
    source_symbol TEXT NOT NULL,
    event_ts_ms INTEGER,
    source_event_ts_ms INTEGER,
    server_utc_offset_seconds INTEGER,
    event_time TEXT,
    observed_at TEXT NOT NULL,
    bid REAL,
    ask REAL,
    spread REAL,
    spread_points REAL,
    age_seconds REAL,
    quality_status TEXT NOT NULL,
    error TEXT,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_quote_snapshots_symbol_time
    ON live_quote_snapshots(symbol, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_live_quote_snapshots_snapshot
    ON live_quote_snapshots(snapshot_id);
CREATE TRIGGER IF NOT EXISTS live_quote_snapshots_no_update
    BEFORE UPDATE ON live_quote_snapshots
    BEGIN SELECT RAISE(ABORT, 'live_quote_snapshots are append-only'); END;
CREATE TRIGGER IF NOT EXISTS live_quote_snapshots_no_delete
    BEFORE DELETE ON live_quote_snapshots
    BEGIN SELECT RAISE(ABORT, 'live_quote_snapshots are append-only'); END;
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LiveMarketDataService:
    def __init__(self, provider_factory: Callable[..., Any] | None = None) -> None:
        self._provider_factory = provider_factory or MetaTrader5QuoteProvider
        self._provider: Any | None = None
        self._broker_label = ""
        self._terminal_name = ""
        self._connected_at: str | None = None
        self._last_snapshot_at: str | None = None
        self._last_error: str | None = None
        self._lock = threading.RLock()

    def _ensure_schema(self) -> None:
        with db_session() as conn:
            conn.executescript(LIVE_MARKET_SCHEMA)
            # Additive migration for databases created by Build 1.0.0.
            existing = {row[1] for row in conn.execute("PRAGMA table_info(live_quote_snapshots)")}
            migrations = {
                "source_event_ts_ms": "INTEGER",
                "server_utc_offset_seconds": "INTEGER",
            }
            for column, sql_type in migrations.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE live_quote_snapshots ADD COLUMN {column} {sql_type}")

    def _guard_configuration(self) -> None:
        if not config.MT5_LIVE_DATA_ENABLED:
            raise RuntimeError(
                "MT5 live quote access is disabled. Set NEXORA_MT5_LIVE_DATA_ENABLED=true "
                "in the local .env after reviewing your provider's data-use terms."
            )
        if not config.MT5_DATA_TERMS_CONFIRMED:
            raise RuntimeError(
                "Data-use confirmation is required. Review your broker/platform terms, "
                "then set NEXORA_MT5_DATA_TERMS_CONFIRMED=true in the local .env."
            )

    def connect(self) -> dict[str, Any]:
        with self._lock:
            self._guard_configuration()
            if self._provider is not None and self._connected_at:
                return self.status()
            provider = self._provider_factory(
                terminal_path=config.MT5_TERMINAL_PATH,
                symbol_map=config.MT5_SYMBOL_MAP,
                max_quote_age_seconds=config.MT5_MAX_QUOTE_AGE_SECONDS,
                server_utc_offset_hours=config.MT5_SERVER_UTC_OFFSET_HOURS,
            )
            try:
                terminal = provider.connect()
            except Exception as exc:
                self._last_error = str(exc)[:1000]
                self._provider = None
                raise
            self._provider = provider
            self._broker_label = str(terminal.get("company") or "Unknown broker")
            self._terminal_name = str(terminal.get("name") or "MetaTrader 5")
            self._connected_at = _utc_now()
            self._last_error = None
            return self.status()

    def capture_snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._guard_configuration()
            if self._provider is None or not self._connected_at:
                raise RuntimeError("Connect MT5 before capturing quotes.")
            observed_at = _utc_now()
            snapshot_id = str(uuid4())
            quotes = self._provider.snapshot()
            self._ensure_schema()
            with db_session() as conn:
                for quote in quotes:
                    conn.execute(
                        """INSERT INTO live_quote_snapshots
                        (row_id,snapshot_id,provider_id,broker_label,symbol,source_symbol,
                         event_ts_ms,source_event_ts_ms,server_utc_offset_seconds,event_time,observed_at,
                         bid,ask,spread,spread_points,age_seconds,quality_status,error,payload_json)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            str(uuid4()), snapshot_id, self._provider.provider_id,
                            self._broker_label, quote["symbol"], quote["source_symbol"],
                            quote.get("event_ts_ms"), quote.get("source_event_ts_ms"),
                            quote.get("server_utc_offset_seconds"), quote.get("event_time"), observed_at,
                            quote.get("bid"), quote.get("ask"), quote.get("spread"),
                            quote.get("spread_points"), quote.get("age_seconds"),
                            quote.get("quality_status", "UNAVAILABLE"), quote.get("error"),
                            json.dumps(quote, sort_keys=True, separators=(",", ":")),
                        ),
                    )
            self._last_snapshot_at = observed_at
            self._last_error = None
            return {
                "status": "OK",
                "provider_id": self._provider.provider_id,
                "broker_label": self._broker_label,
                "snapshot_id": snapshot_id,
                "observed_at": observed_at,
                "quote_count": len(quotes),
                "valid_quote_count": sum(q.get("quality_status") == "VALID" for q in quotes),
                "quotes": quotes,
                "server_utc_offset_hours": config.MT5_SERVER_UTC_OFFSET_HOURS,
                "mode": "READ_ONLY_QUOTE_SNAPSHOT",
                "live_trading_enabled": False,
            }

    def disconnect(self) -> dict[str, Any]:
        with self._lock:
            if self._provider is not None:
                try:
                    self._provider.disconnect()
                finally:
                    self._provider = None
            self._connected_at = None
            self._broker_label = ""
            self._terminal_name = ""
            self._last_error = None
            return self.status()

    def status(self) -> dict[str, Any]:
        self._ensure_schema()
        latest: list[dict[str, Any]] = []
        with db_session() as conn:
            for symbol in config.MT5_SYMBOL_MAP:
                row = conn.execute(
                    """SELECT snapshot_id,provider_id,broker_label,symbol,source_symbol,
                              event_time,observed_at,bid,ask,spread,spread_points,age_seconds,
                              quality_status,error,source_event_ts_ms,server_utc_offset_seconds
                       FROM live_quote_snapshots WHERE symbol=?
                       ORDER BY observed_at DESC,row_id DESC LIMIT 1""",
                    (symbol,),
                ).fetchone()
                if row is not None:
                    latest.append(dict(row))
        return {
            "enabled": bool(config.MT5_LIVE_DATA_ENABLED),
            "data_terms_acknowledged": bool(config.MT5_DATA_TERMS_CONFIRMED),
            "connected": self._provider is not None and self._connected_at is not None,
            "provider_id": "mt5_broker_terminal",
            "broker_label": self._broker_label or None,
            "terminal_name": self._terminal_name or None,
            "connected_at": self._connected_at,
            "last_snapshot_at": self._last_snapshot_at,
            "last_error": self._last_error,
            "latest_quotes": latest,
            "server_utc_offset_hours": config.MT5_SERVER_UTC_OFFSET_HOURS,
            "live_trading_enabled": False,
            "note": (
                "Broker-specific MT5 quote snapshots only. This is not a consolidated global Forex feed, "
                "not a continuous tick recorder and not an execution connection. MT5 timestamps are "
                "converted using the configured broker-server UTC offset; raw timestamps are retained."
            ),
        }

    def history(self, symbol: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        self._ensure_schema()
        bounded = max(1, min(int(limit), 1000))
        normalized = symbol.upper().replace("/", "").strip() if symbol else None
        if normalized and normalized not in config.MT5_SYMBOL_MAP:
            raise ValueError(f"Unsupported active Forex pair: {normalized}")
        with db_session() as conn:
            if normalized:
                rows = conn.execute(
                    """SELECT snapshot_id,provider_id,broker_label,symbol,source_symbol,
                              event_time,observed_at,bid,ask,spread,spread_points,age_seconds,
                              quality_status,error,source_event_ts_ms,server_utc_offset_seconds,payload_json
                       FROM live_quote_snapshots WHERE symbol=? ORDER BY observed_at DESC LIMIT ?""",
                    (normalized, bounded),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT snapshot_id,provider_id,broker_label,symbol,source_symbol,
                              event_time,observed_at,bid,ask,spread,spread_points,age_seconds,
                              quality_status,error,source_event_ts_ms,server_utc_offset_seconds,payload_json
                       FROM live_quote_snapshots ORDER BY observed_at DESC LIMIT ?""",
                    (bounded,),
                ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["quote"] = json.loads(item.pop("payload_json"))
            result.append(item)
        return result

    def reset_for_tests(self) -> None:
        self.disconnect()
        self._last_snapshot_at = None
        self._last_error = None


live_market_service = LiveMarketDataService()
