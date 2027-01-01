"""Read-only active-broker quote quality inspection with append-only audit snapshots."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from ..core import config
from ..core.database import db_session
from .live_paper import _current_source

RELIABILITY_SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_quote_reliability_audits (
    audit_id TEXT PRIMARY KEY,
    inspected_at TEXT NOT NULL,
    provider_id TEXT,
    broker_label TEXT,
    overall_status TEXT NOT NULL,
    fresh_count INTEGER NOT NULL,
    stale_count INTEGER NOT NULL,
    invalid_count INTEGER NOT NULL,
    missing_count INTEGER NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paper_quote_reliability_time
    ON paper_quote_reliability_audits(inspected_at DESC);
CREATE TRIGGER IF NOT EXISTS paper_quote_reliability_audits_no_update
    BEFORE UPDATE ON paper_quote_reliability_audits
    BEGIN SELECT RAISE(ABORT, 'paper_quote_reliability_audits are append-only'); END;
CREATE TRIGGER IF NOT EXISTS paper_quote_reliability_audits_no_delete
    BEFORE DELETE ON paper_quote_reliability_audits
    BEGIN SELECT RAISE(ABORT, 'paper_quote_reliability_audits are append-only'); END;
"""


def ensure_reliability_schema(conn=None) -> None:
    if conn is not None:
        conn.executescript(RELIABILITY_SCHEMA)
        return
    with db_session() as owned:
        owned.executescript(RELIABILITY_SCHEMA)


def inspect_quote_reliability(*, now: datetime | None = None,
                              max_age_seconds: float | None = None) -> dict[str, Any]:
    """Inspect latest recorded quotes for all configured pairs; never contacts a provider."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    now_ms = int(current.astimezone(timezone.utc).timestamp() * 1000)
    max_age = float(max_age_seconds if max_age_seconds is not None else config.MT5_MAX_QUOTE_AGE_SECONDS)
    if not math.isfinite(max_age) or max_age <= 0:
        raise ValueError("max_age_seconds must be a finite positive number")

    try:
        source = _current_source()
    except Exception as exc:
        source = None
        source_error = str(exc)[:300]
    else:
        source_error = None

    items: list[dict[str, Any]] = []
    if source is None:
        for symbol in config.MT5_SYMBOL_MAP:
            items.append({"symbol": symbol, "status": "DISCONNECTED", "age_seconds": None,
                          "reason": source_error or "No active MT5 source is connected."})
    else:
        provider_id, broker_label = source
        with db_session() as conn:
            table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_ticks'"
            ).fetchone()
            for symbol in config.MT5_SYMBOL_MAP:
                if not table:
                    items.append({"symbol": symbol, "status": "MISSING", "age_seconds": None,
                                  "reason": "The live tick recorder table is not available yet."})
                    continue
                row = conn.execute(
                    """SELECT tick_id,event_ts_ms,bid,ask,quality_status,observed_at
                       FROM live_ticks WHERE symbol=? AND provider_id=? AND broker_label=?
                       ORDER BY event_ts_ms DESC,observed_at DESC,rowid DESC LIMIT 1""",
                    (symbol, provider_id, broker_label),
                ).fetchone()
                if row is None:
                    items.append({"symbol": symbol, "status": "MISSING", "age_seconds": None,
                                  "reason": "No recorded quote exists for the active broker."})
                    continue
                try:
                    age = (now_ms - int(row["event_ts_ms"])) / 1000.0 if row["event_ts_ms"] is not None else None
                except (TypeError, ValueError, OverflowError):
                    age = None
                status = "FRESH"
                reason = "Latest recorded quote is valid and within the configured age limit."
                try:
                    bid = float(row["bid"]) if row["bid"] is not None else float("nan")
                    ask = float(row["ask"]) if row["ask"] is not None else float("nan")
                except (TypeError, ValueError, OverflowError):
                    bid = ask = float("nan")
                if row["quality_status"] != "VALID" or not math.isfinite(bid) or not math.isfinite(ask):
                    status, reason = "INVALID", "Latest recorded quote is not a finite, valid two-sided quote."
                elif bid <= 0 or ask < bid:
                    status, reason = "INVALID", "Bid/ask values failed price validation."
                elif age is None:
                    status, reason = "INVALID", "Quote event timestamp is unavailable."
                elif age < -5:
                    status, reason = "INVALID", "Quote event timestamp is more than five seconds in the future."
                elif age > max_age:
                    status, reason = "STALE", f"Quote is {age:.1f}s old; configured maximum is {max_age:.1f}s."
                items.append({"symbol": symbol, "status": status,
                              "age_seconds": round(age, 3) if age is not None else None,
                              "tick_id": row["tick_id"], "observed_at": row["observed_at"],
                              "reason": reason})

    counts = {key.lower(): sum(item["status"] == key for item in items)
              for key in ("FRESH", "STALE", "INVALID", "MISSING", "DISCONNECTED")}
    if counts["disconnected"] == len(items):
        overall = "DISCONNECTED"
    elif counts["fresh"] == len(items):
        overall = "HEALTHY"
    else:
        overall = "DEGRADED"
    return {
        "inspected_at": current.astimezone(timezone.utc).isoformat(),
        "provider_id": source[0] if source else None,
        "broker_label": source[1] if source else None,
        "overall_status": overall,
        "max_quote_age_seconds": max_age,
        "summary": counts,
        "items": items,
        "read_only": True,
        "live_trading_enabled": False,
        "note": "Local SQLite quote inspection only. This endpoint does not connect MT5, start the recorder, or control the protection monitor.",
    }


def record_quote_reliability_audit(*, max_age_seconds: float | None = None) -> dict[str, Any]:
    snapshot = inspect_quote_reliability(max_age_seconds=max_age_seconds)
    ensure_reliability_schema()
    summary = snapshot["summary"]
    audit_id = str(uuid4())
    with db_session() as conn:
        conn.execute(
            """INSERT INTO paper_quote_reliability_audits
               (audit_id,inspected_at,provider_id,broker_label,overall_status,
                fresh_count,stale_count,invalid_count,missing_count,payload_json)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (audit_id, snapshot["inspected_at"], snapshot["provider_id"], snapshot["broker_label"],
             snapshot["overall_status"], summary["fresh"], summary["stale"],
             summary["invalid"], summary["missing"] + summary["disconnected"],
             json.dumps(snapshot, sort_keys=True)),
        )
    snapshot["audit_id"] = audit_id
    return snapshot


def list_quote_reliability_audits(limit: int = 20) -> list[dict[str, Any]]:
    ensure_reliability_schema()
    bounded = max(1, min(int(limit), 100))
    with db_session() as conn:
        rows = conn.execute(
            "SELECT audit_id,inspected_at,overall_status,payload_json FROM paper_quote_reliability_audits ORDER BY inspected_at DESC LIMIT ?",
            (bounded,),
        ).fetchall()
    result = []
    for row in rows:
        try:
            payload = json.loads(row["payload_json"])
        except (TypeError, ValueError, json.JSONDecodeError):
            payload = {}
        result.append({"audit_id": row["audit_id"], "inspected_at": row["inspected_at"],
                       "overall_status": row["overall_status"], "snapshot": payload})
    return result
