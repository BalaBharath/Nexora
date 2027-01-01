"""Append-only, source-scoped UTC OHLC bars derived from valid live quote ticks."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

from ..core import config
from ..core.database import db_session

TIMEFRAME_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}
BAR_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_tick_bars (
    bar_id TEXT PRIMARY KEY, provider_id TEXT NOT NULL, broker_label TEXT NOT NULL,
    symbol TEXT NOT NULL, timeframe TEXT NOT NULL, bar_open_ms INTEGER NOT NULL,
    bar_open_time TEXT NOT NULL, bar_close_time TEXT NOT NULL,
    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
    bid_open REAL NOT NULL, bid_high REAL NOT NULL, bid_low REAL NOT NULL, bid_close REAL NOT NULL,
    ask_open REAL NOT NULL, ask_high REAL NOT NULL, ask_low REAL NOT NULL, ask_close REAL NOT NULL,
    mean_spread REAL NOT NULL, tick_count INTEGER NOT NULL,
    first_event_ms INTEGER NOT NULL, last_event_ms INTEGER NOT NULL,
    revision INTEGER NOT NULL, payload_sha256 TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(provider_id,broker_label,symbol,timeframe,bar_open_ms,revision)
);
CREATE INDEX IF NOT EXISTS idx_live_tick_bars_lookup
    ON live_tick_bars(provider_id,broker_label,symbol,timeframe,bar_open_ms DESC,revision DESC);
CREATE TRIGGER IF NOT EXISTS live_tick_bars_no_update BEFORE UPDATE ON live_tick_bars
    BEGIN SELECT RAISE(ABORT, 'live_tick_bars are append-only'); END;
CREATE TRIGGER IF NOT EXISTS live_tick_bars_no_delete BEFORE DELETE ON live_tick_bars
    BEGIN SELECT RAISE(ABORT, 'live_tick_bars are append-only'); END;
"""


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


class LiveTickBarService:
    def _ensure_schema(self) -> None:
        with db_session() as conn:
            conn.executescript(BAR_SCHEMA)

    def build_bars(self, timeframe: str = "1m", lookback_minutes: int = 60) -> dict:
        if timeframe not in TIMEFRAME_MS:
            raise ValueError(f"Unsupported live timeframe: {timeframe}. Use {', '.join(TIMEFRAME_MS)}")
        lookback = max(1, min(int(lookback_minutes), 259200))
        self._ensure_schema()
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        duration = TIMEFRAME_MS[timeframe]
        start_ms = now_ms - lookback * 60_000
        inserted = revised = unchanged = rejected = 0
        # Each provider/broker is an independent series. Never combine ticks from
        # different OTC quote streams merely because the pair and timestamps match.
        by_source: dict[tuple[str, str, str], dict[int, list[dict]]] = defaultdict(
            lambda: defaultdict(list)
        )

        with db_session() as conn:
            for symbol in config.MT5_SYMBOL_MAP:
                rows = conn.execute(
                    """SELECT rowid AS sequence,provider_id,broker_label,event_ts_ms,bid,ask
                       FROM live_ticks
                       WHERE symbol=? AND event_ts_ms>=? AND event_ts_ms<=? AND quality_status='VALID'
                       ORDER BY event_ts_ms DESC,rowid DESC LIMIT 50000""",
                    (symbol, start_ms, now_ms),
                ).fetchall()
                rows = list(reversed(rows))
                for row in rows:
                    bid, ask = float(row["bid"]), float(row["ask"])
                    if bid <= 0 or ask < bid:
                        rejected += 1
                        continue
                    event_ms = int(row["event_ts_ms"])
                    bucket = (event_ms // duration) * duration
                    if bucket + duration > now_ms:
                        continue
                    source_key = (
                        str(row["provider_id"]), str(row["broker_label"]), symbol
                    )
                    by_source[source_key][bucket].append({
                        "event_ts_ms": event_ms, "sequence": int(row["sequence"]),
                        "bid": bid, "ask": ask,
                        "mid": (bid + ask) / 2.0, "spread": ask - bid,
                    })

            for (provider_id, broker_label, symbol), buckets in by_source.items():
                for bucket, ticks in sorted(buckets.items()):
                    ticks.sort(key=lambda x: (x["event_ts_ms"], x["sequence"]))

                    def ohlc(key: str) -> tuple[float, float, float, float]:
                        values = [float(item[key]) for item in ticks]
                        return values[0], max(values), min(values), values[-1]

                    mid = ohlc("mid")
                    bid = ohlc("bid")
                    ask = ohlc("ask")
                    mean_spread = sum(x["spread"] for x in ticks) / len(ticks)
                    payload = {
                        "provider_id": provider_id, "broker_label": broker_label,
                        "symbol": symbol, "timeframe": timeframe, "bar_open_ms": bucket,
                        "mid": mid, "bid": bid, "ask": ask,
                        "mean_spread": mean_spread, "tick_count": len(ticks),
                        "first_event_ms": ticks[0]["event_ts_ms"],
                        "last_event_ms": ticks[-1]["event_ts_ms"],
                    }
                    digest = hashlib.sha256(
                        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
                    ).hexdigest()
                    prior = conn.execute(
                        """SELECT revision,payload_sha256 FROM live_tick_bars
                           WHERE provider_id=? AND broker_label=? AND symbol=? AND timeframe=? AND bar_open_ms=?
                           ORDER BY revision DESC LIMIT 1""",
                        (provider_id, broker_label, symbol, timeframe, bucket),
                    ).fetchone()
                    if prior and prior["payload_sha256"] == digest:
                        unchanged += 1
                        continue
                    revision = int(prior["revision"] + 1) if prior else 1
                    open_ms, close_ms = bucket, bucket + duration
                    conn.execute(
                        """INSERT INTO live_tick_bars
                        (bar_id,provider_id,broker_label,symbol,timeframe,bar_open_ms,bar_open_time,bar_close_time,
                         open,high,low,close,bid_open,bid_high,bid_low,bid_close,
                         ask_open,ask_high,ask_low,ask_close,mean_spread,tick_count,
                         first_event_ms,last_event_ms,revision,payload_sha256,created_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (str(uuid4()), provider_id, broker_label, symbol, timeframe, bucket,
                         _iso(open_ms), _iso(close_ms), *mid, *bid, *ask,
                         mean_spread, len(ticks), ticks[0]["event_ts_ms"], ticks[-1]["event_ts_ms"],
                         revision, digest, datetime.now(timezone.utc).isoformat()),
                    )
                    inserted += 1
                    revised += int(prior is not None)

        return {
            "timeframe": timeframe, "lookback_minutes": lookback,
            "inserted_bars": inserted, "revised_bars": revised,
            "unchanged_bars": unchanged, "rejected_ticks": rejected,
            "symbols_with_bars": len({key[2] for key in by_source}),
            "source_streams_with_bars": len(by_source),
            "complete_only": True, "source": "mt5_broker_terminal",
        }

    def list_bars(self, symbol: str | None = None, timeframe: str = "1m", limit: int = 100) -> list[dict]:
        if timeframe not in TIMEFRAME_MS:
            raise ValueError(f"Unsupported live timeframe: {timeframe}")
        normalized = symbol.upper().replace("/", "").strip() if symbol else None
        if normalized and normalized not in config.MT5_SYMBOL_MAP:
            raise ValueError(f"Unsupported active Forex pair: {normalized}")
        bounded = max(1, min(int(limit), 1000))
        self._ensure_schema()
        with db_session() as conn:
            sql = """SELECT b.* FROM live_tick_bars b JOIN (
                       SELECT provider_id,broker_label,symbol,timeframe,bar_open_ms,MAX(revision) AS revision
                       FROM live_tick_bars WHERE timeframe=?
                       GROUP BY provider_id,broker_label,symbol,timeframe,bar_open_ms
                   ) latest ON latest.provider_id=b.provider_id AND latest.broker_label=b.broker_label
                     AND latest.symbol=b.symbol AND latest.timeframe=b.timeframe
                     AND latest.bar_open_ms=b.bar_open_ms AND latest.revision=b.revision"""
            if normalized:
                rows = conn.execute(
                    sql + " WHERE b.symbol=? ORDER BY b.bar_open_ms DESC,b.broker_label LIMIT ?",
                    (timeframe, normalized, bounded),
                ).fetchall()
            else:
                rows = conn.execute(
                    sql + " ORDER BY b.bar_open_ms DESC,b.broker_label LIMIT ?",
                    (timeframe, bounded),
                ).fetchall()
        return [dict(row) for row in rows]


live_tick_bar_service = LiveTickBarService()
