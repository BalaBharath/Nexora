"""Append-only lifecycle journal for read-only live Forex research candidates."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Iterable
from uuid import uuid4

from ..core.database import db_session
from .live_intelligence import live_intelligence_service

JOURNAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_opportunity_journal (
    event_id TEXT PRIMARY KEY,
    event_key TEXT NOT NULL UNIQUE,
    event_time TEXT NOT NULL,
    event_type TEXT NOT NULL,
    candidate_id TEXT NOT NULL DEFAULT '',
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    broker_label TEXT NOT NULL,
    strategy_id TEXT,
    direction TEXT,
    signal_strength REAL,
    rank INTEGER,
    regime TEXT,
    data_state TEXT,
    bar_close_time TEXT,
    reason TEXT,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_opportunity_journal_time
    ON live_opportunity_journal(event_time DESC, event_id);
CREATE INDEX IF NOT EXISTS idx_live_opportunity_journal_candidate
    ON live_opportunity_journal(provider_id,broker_label,timeframe,candidate_id,event_time DESC);
CREATE TRIGGER IF NOT EXISTS live_opportunity_journal_no_update
    BEFORE UPDATE ON live_opportunity_journal
    BEGIN SELECT RAISE(ABORT, 'live_opportunity_journal is append-only'); END;
CREATE TRIGGER IF NOT EXISTS live_opportunity_journal_no_delete
    BEFORE DELETE ON live_opportunity_journal
    BEGIN SELECT RAISE(ABORT, 'live_opportunity_journal is append-only'); END;
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_opportunity_journal_schema() -> None:
    with db_session() as conn:
        conn.executescript(JOURNAL_SCHEMA)


def make_event_key(*parts: str) -> str:
    """Return a stable compact key; source identity is part of every candidate key."""
    raw = "\x1f".join(str(part or "") for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def should_record_data_state(previous: str | None, current: str) -> bool:
    return previous != current


def candidates_to_invalidate(
    active_candidates: Iterable[dict[str, Any]],
    current_candidate_ids: set[str],
    ready_symbols: set[str],
) -> list[dict[str, Any]]:
    """Only invalidate a candidate when its pair has a READY current snapshot."""
    return [
        row for row in active_candidates
        if str(row.get("symbol") or "") in ready_symbols
        and str(row.get("candidate_id") or "") not in current_candidate_ids
    ]


def _insert_event(conn, *, event_type: str, event_key: str, event_time: str,
                  symbol: str, timeframe: str, provider_id: str, broker_label: str,
                  candidate_id: str = "", strategy_id: str | None = None,
                  direction: str | None = None, signal_strength: float | None = None,
                  rank: int | None = None, regime: str | None = None,
                  data_state: str | None = None, bar_close_time: str | None = None,
                  reason: str | None = None, payload: dict[str, Any] | None = None) -> bool:
    cursor = conn.execute(
        """INSERT OR IGNORE INTO live_opportunity_journal
           (event_id,event_key,event_time,event_type,candidate_id,symbol,timeframe,
            provider_id,broker_label,strategy_id,direction,signal_strength,rank,regime,
            data_state,bar_close_time,reason,payload_json)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (str(uuid4()), event_key, event_time, event_type, candidate_id, symbol,
         timeframe, provider_id, broker_label, strategy_id, direction,
         signal_strength, rank, regime, data_state, bar_close_time, reason,
         json.dumps(payload or {}, sort_keys=True, separators=(",", ":"))),
    )
    return cursor.rowcount == 1


def _active_candidates(conn, provider_id: str, broker_label: str, timeframe: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT detected.* FROM live_opportunity_journal detected
           WHERE detected.event_type='CANDIDATE_DETECTED'
             AND detected.provider_id=? AND detected.broker_label=? AND detected.timeframe=?
             AND NOT EXISTS (
                 SELECT 1 FROM live_opportunity_journal closed
                 WHERE closed.provider_id=detected.provider_id
                   AND closed.broker_label=detected.broker_label
                   AND closed.candidate_id=detected.candidate_id
                   AND closed.event_type='CANDIDATE_NO_LONGER_QUALIFIED'
             )
           ORDER BY detected.event_time DESC""",
        (provider_id, broker_label, timeframe),
    ).fetchall()
    return [dict(row) for row in rows]


def capture_opportunity_snapshot(timeframe: str = "1m") -> dict[str, Any]:
    """Capture one explicit read-only snapshot and append lifecycle transitions.

    The caller controls cadence. This function never starts the MT5 recorder and
    never creates, edits, closes or routes a paper/real order.
    """
    if timeframe != "1m":
        raise ValueError("The opportunity journal currently supports the 1m monitor only")

    snapshot = live_intelligence_service.snapshot(timeframe)
    captured_at = _now()
    provider_id = snapshot.get("source_provider_id")
    broker_label = snapshot.get("source_broker_label")
    connected = bool(snapshot.get("active_adapter_connected") and provider_id and broker_label)
    source_known = bool(provider_id and broker_label)
    if not source_known:
        return {
            "recorded": False,
            "captured_at": captured_at,
            "provider_id": provider_id,
            "broker_label": broker_label,
            "data_states": {str(item.get("symbol")): item.get("data_state") for item in snapshot.get("items", [])},
            "candidates_seen": 0,
            "events_written": 0,
            "reason": "No known MT5 provider/broker source exists yet. Connect a broker and record at least one valid source tick.",
            "live_trading_enabled": False,
        }

    items = {str(item.get("symbol")): item for item in snapshot.get("items", [])}
    candidates: list[dict[str, Any]] = []
    if connected:
        for item in snapshot.get("items", []):
            if item.get("data_state") == "READY":
                candidates.extend(item.get("candidates") or [])
    current_ids = {str(candidate.get("candidate_id") or "") for candidate in candidates}
    ready_symbols = {symbol for symbol, item in items.items()
                     if connected and item.get("data_state") == "READY"}
    events_written = 0
    invalidated = 0

    ensure_opportunity_journal_schema()
    with db_session() as conn:
        previous_active = _active_candidates(conn, str(provider_id), str(broker_label), timeframe)

        # Log only data-state transitions, not every 15-second poll.
        for symbol, item in items.items():
            state = str(item.get("data_state") or "UNKNOWN")
            prior = conn.execute(
                """SELECT event_id,data_state FROM live_opportunity_journal
                   WHERE event_type='DATA_STATE_CHANGED' AND provider_id=? AND broker_label=?
                     AND symbol=? AND timeframe=?
                   ORDER BY rowid DESC LIMIT 1""",
                (str(provider_id), str(broker_label), symbol, timeframe),
            ).fetchone()
            previous_state = str(prior["data_state"]) if prior and prior["data_state"] is not None else None
            if should_record_data_state(previous_state, state):
                previous_event_id = str(prior["event_id"]) if prior else "INITIAL"
                event_key = make_event_key("DATA_STATE_CHANGED", str(provider_id), str(broker_label),
                                           symbol, timeframe, previous_event_id, state,
                                           str(item.get("features", {}).get("last_bar_close_time") or ""))
                events_written += int(_insert_event(
                    conn, event_type="DATA_STATE_CHANGED", event_key=event_key,
                    event_time=captured_at, symbol=symbol, timeframe=timeframe,
                    provider_id=str(provider_id), broker_label=str(broker_label),
                    regime=str((item.get("regime") or {}).get("regime") or ""),
                    data_state=state,
                    bar_close_time=(item.get("features") or {}).get("last_bar_close_time"),
                    reason=item.get("block_reason") or f"Data state changed from {previous_state or 'UNKNOWN'} to {state}.",
                    payload={"previous_state": previous_state, "current_state": state,
                             "last_quote": item.get("last_quote"),
                             "last_bar_age_seconds": item.get("last_bar_age_seconds"),
                             "features": item.get("features") or {},
                             "regime": item.get("regime") or {}},
                ))

        # Append each candidate only once for this provider/broker and completed bar.
        for candidate in candidates:
            candidate_id = str(candidate.get("candidate_id") or "")
            symbol = str(candidate.get("symbol") or "")
            if not candidate_id or not symbol:
                continue
            item = items.get(symbol) or {}
            event_key = make_event_key("CANDIDATE_DETECTED", str(provider_id), str(broker_label), candidate_id)
            events_written += int(_insert_event(
                conn, event_type="CANDIDATE_DETECTED", event_key=event_key,
                event_time=captured_at, symbol=symbol, timeframe=timeframe,
                provider_id=str(provider_id), broker_label=str(broker_label),
                candidate_id=candidate_id,
                strategy_id=str(candidate.get("strategy_id") or ""),
                direction=str(candidate.get("direction") or ""),
                signal_strength=float(candidate.get("signal_strength") or 0.0),
                rank=int(candidate.get("rank") or 0),
                regime=str(candidate.get("regime") or ""),
                data_state=str(item.get("data_state") or "UNKNOWN"),
                bar_close_time=str(candidate.get("bar_close_time") or ""),
                reason=str(candidate.get("reason") or ""),
                payload={"candidate": candidate, "features": item.get("features") or {},
                         "regime": item.get("regime") or {},
                         "last_quote": item.get("last_quote"),
                         "provider_id": provider_id, "broker_label": broker_label},
            ))

        # If fresh valid data says a prior candidate has disappeared, record why.
        # A stale/disconnected/warming pair must not falsely invalidate a candidate.
        for old in candidates_to_invalidate(previous_active, current_ids, ready_symbols):
            candidate_id = str(old.get("candidate_id") or "")
            event_key = make_event_key("CANDIDATE_NO_LONGER_QUALIFIED", str(provider_id),
                                       str(broker_label), candidate_id)
            events_written += int(_insert_event(
                conn, event_type="CANDIDATE_NO_LONGER_QUALIFIED", event_key=event_key,
                event_time=captured_at, symbol=str(old["symbol"]), timeframe=timeframe,
                provider_id=str(provider_id), broker_label=str(broker_label),
                candidate_id=candidate_id, strategy_id=old.get("strategy_id"),
                direction=old.get("direction"), signal_strength=old.get("signal_strength"),
                rank=old.get("rank"), regime=old.get("regime"), data_state="READY",
                bar_close_time=old.get("bar_close_time"),
                reason="The pair has a READY current snapshot, but this candidate is no longer present in the latest completed-bar research output.",
                payload={"previous_candidate_event_id": old.get("event_id"),
                         "previous_reason": old.get("reason")},
            ))
            invalidated += 1

    return {
        "recorded": True,
        "captured_at": captured_at,
        "provider_id": str(provider_id),
        "broker_label": str(broker_label),
        "data_states": {symbol: item.get("data_state") for symbol, item in items.items()},
        "candidates_seen": len(candidates),
        "events_written": events_written,
        "candidates_no_longer_qualified": invalidated,
        "reason": None if connected else (
            "The active adapter is disconnected. Last-known-source data-state transitions were recorded; candidate invalidation was suppressed."
        ),
        "active_adapter_connected": connected,
        "live_trading_enabled": False,
    }


def list_opportunity_events(limit: int = 50, symbol: str | None = None) -> dict[str, Any]:
    ensure_opportunity_journal_schema()
    bounded = max(1, min(int(limit), 250))
    normalized = symbol.upper().replace("/", "").strip() if symbol else None
    with db_session() as conn:
        if normalized:
            rows = conn.execute(
                "SELECT * FROM live_opportunity_journal WHERE symbol=? ORDER BY rowid DESC LIMIT ?",
                (normalized, bounded),
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) AS count FROM live_opportunity_journal WHERE symbol=?", (normalized,)).fetchone()["count"]
        else:
            rows = conn.execute(
                "SELECT * FROM live_opportunity_journal ORDER BY rowid DESC LIMIT ?", (bounded,)
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) AS count FROM live_opportunity_journal").fetchone()["count"]
    items = []
    for row in rows:
        item = dict(row)
        try:
            item["payload"] = json.loads(item.pop("payload_json"))
        except (TypeError, ValueError):
            item["payload"] = {}
        items.append(item)
    return {"items": items, "total_count": int(total), "limit": bounded, "append_only": True}


def opportunity_journal_status() -> dict[str, Any]:
    ensure_opportunity_journal_schema()
    with db_session() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS event_count,MAX(event_time) AS last_event_at FROM live_opportunity_journal"
        ).fetchone()
    return {"event_count": int(row["event_count"]), "last_event_at": row["last_event_at"],
            "capture_policy": "explicit UI capture; 15-second cadence while enabled",
            "background_worker": False, "append_only": True, "live_trading_enabled": False}
