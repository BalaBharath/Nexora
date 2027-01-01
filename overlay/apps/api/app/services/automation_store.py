"""Persistent controls, audit events and replay/forward-report storage."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from uuid import uuid4

from ..core.database import db_session

DEFAULT_CONTROL = {
    "enabled": False,
    "minimum_rule_strength": 0.60,
    "maximum_spread_bps": 5.0,
    "risk_percent": 0.25,
    "maximum_open_positions": 3,
    "maximum_trades_per_utc_day": 5,
    "maximum_quantity_units": 10000,
    "stop_atr_multiple": 1.5,
    "target_r_multiple": 2.0,
    "poll_interval_seconds": 5,
    "protection_poll_interval_seconds": 2,
    "slippage_bps": 1.0,
    "commission_bps_per_side": 1.0,
}

AUTOMATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS nexora_automation_control (
    control_id INTEGER PRIMARY KEY CHECK(control_id=1),
    config_json TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS nexora_automation_events (
    event_id TEXT PRIMARY KEY,
    event_time TEXT NOT NULL,
    event_type TEXT NOT NULL,
    status TEXT NOT NULL,
    candidate_id TEXT,
    symbol TEXT,
    reason TEXT,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nexora_automation_events_time
    ON nexora_automation_events(event_time DESC);
CREATE TRIGGER IF NOT EXISTS nexora_automation_events_no_update
    BEFORE UPDATE ON nexora_automation_events
    BEGIN SELECT RAISE(ABORT, 'nexora_automation_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS nexora_automation_events_no_delete
    BEFORE DELETE ON nexora_automation_events
    BEGIN SELECT RAISE(ABORT, 'nexora_automation_events are append-only'); END;
CREATE TABLE IF NOT EXISTS nexora_paper_automation_attempts (
    attempt_id TEXT PRIMARY KEY,
    candidate_key TEXT NOT NULL UNIQUE,
    candidate_id TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    broker_label TEXT NOT NULL,
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    order_id TEXT,
    position_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nexora_paper_automation_attempts_time
    ON nexora_paper_automation_attempts(created_at DESC);
CREATE TABLE IF NOT EXISTS nexora_historical_trade_replays (
    replay_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    config_json TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    trades_json TEXT NOT NULL,
    symbol_results_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nexora_historical_trade_replays_time
    ON nexora_historical_trade_replays(created_at DESC);
CREATE TRIGGER IF NOT EXISTS nexora_historical_trade_replays_no_update
    BEFORE UPDATE ON nexora_historical_trade_replays
    BEGIN SELECT RAISE(ABORT, 'nexora_historical_trade_replays are append-only'); END;
CREATE TRIGGER IF NOT EXISTS nexora_historical_trade_replays_no_delete
    BEFORE DELETE ON nexora_historical_trade_replays
    BEGIN SELECT RAISE(ABORT, 'nexora_historical_trade_replays are append-only'); END;
CREATE TABLE IF NOT EXISTS nexora_paper_forward_assessments (
    assessment_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    provider_id TEXT,
    broker_label TEXT,
    report_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nexora_paper_forward_assessments_time
    ON nexora_paper_forward_assessments(created_at DESC);
CREATE TRIGGER IF NOT EXISTS nexora_paper_forward_assessments_no_update
    BEFORE UPDATE ON nexora_paper_forward_assessments
    BEGIN SELECT RAISE(ABORT, 'nexora_paper_forward_assessments are append-only'); END;
CREATE TRIGGER IF NOT EXISTS nexora_paper_forward_assessments_no_delete
    BEFORE DELETE ON nexora_paper_forward_assessments
    BEGIN SELECT RAISE(ABORT, 'nexora_paper_forward_assessments are append-only'); END;
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_automation_schema() -> None:
    with db_session() as conn:
        conn.executescript(AUTOMATION_SCHEMA)
        row = conn.execute(
            "SELECT control_id FROM nexora_automation_control WHERE control_id=1"
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO nexora_automation_control(control_id,config_json,revision,updated_at) VALUES(1,?,1,?)",
                (json.dumps(DEFAULT_CONTROL, sort_keys=True), utc_now()),
            )


def get_control() -> dict:
    ensure_automation_schema()
    with db_session() as conn:
        row = conn.execute(
            "SELECT config_json,revision,updated_at FROM nexora_automation_control WHERE control_id=1"
        ).fetchone()
    config = dict(DEFAULT_CONTROL)
    config.update(json.loads(row["config_json"]))
    return {"config": config, "revision": int(row["revision"]), "updated_at": row["updated_at"]}


def _bounded_number(name: str, value, lower: float, upper: float, integer: bool = False):
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be a finite number")
    if integer and not numeric.is_integer():
        raise ValueError(f"{name} must be a whole number")
    parsed = int(numeric) if integer else numeric
    if parsed < lower or parsed > upper:
        raise ValueError(f"{name} must be between {lower:g} and {upper:g}")
    return parsed


def validate_control_patch(values: dict) -> dict:
    result = {}
    limits = {
        "minimum_rule_strength": (0.10, 0.99, False),
        "maximum_spread_bps": (0.1, 30.0, False),
        "risk_percent": (0.01, 0.50, False),
        "maximum_open_positions": (1, 5, True),
        "maximum_trades_per_utc_day": (1, 20, True),
        "maximum_quantity_units": (1, 1_000_000, True),
        "stop_atr_multiple": (0.5, 5.0, False),
        "target_r_multiple": (0.5, 10.0, False),
        "poll_interval_seconds": (3, 60, True),
        "protection_poll_interval_seconds": (1, 60, True),
        "slippage_bps": (0.0, 100.0, False),
        "commission_bps_per_side": (0.0, 100.0, False),
    }
    unknown = set(values) - set(limits) - {"enabled"}
    if unknown:
        raise ValueError("Unsupported control fields: " + ", ".join(sorted(unknown)))
    for key, value in values.items():
        if key == "enabled":
            if not isinstance(value, bool):
                raise ValueError("enabled must be a boolean")
            result[key] = value
        elif value is not None:
            low, high, integer = limits[key]
            result[key] = _bounded_number(key, value, low, high, integer)
    return result


def update_control(values: dict) -> dict:
    patch = validate_control_patch(values)
    current = get_control()
    config = dict(current["config"])
    config.update(patch)
    ensure_automation_schema()
    with db_session() as conn:
        conn.execute(
            "UPDATE nexora_automation_control SET config_json=?,revision=revision+1,updated_at=? WHERE control_id=1",
            (json.dumps(config, sort_keys=True), utc_now()),
        )
    record_automation_event(
        "CONTROL_UPDATED", "SAVED", payload={"changed_fields": sorted(patch), "enabled": config["enabled"]}
    )
    return get_control()


def record_automation_event(event_type: str, status: str, *, candidate_id: str | None = None,
                            symbol: str | None = None, reason: str | None = None,
                            payload: dict | None = None) -> str:
    ensure_automation_schema()
    event_id = str(uuid4())
    with db_session() as conn:
        conn.execute(
            """INSERT INTO nexora_automation_events
               (event_id,event_time,event_type,status,candidate_id,symbol,reason,payload_json)
               VALUES(?,?,?,?,?,?,?,?)""",
            (event_id, utc_now(), str(event_type), str(status), candidate_id, symbol, reason,
             json.dumps(payload or {}, sort_keys=True, separators=(",", ":"))),
        )
    return event_id


def list_automation_events(limit: int = 100) -> dict:
    ensure_automation_schema()
    bounded = max(1, min(int(limit), 500))
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM nexora_automation_events ORDER BY event_time DESC,event_id DESC LIMIT ?",
            (bounded,),
        ).fetchall()
        count = conn.execute("SELECT COUNT(*) AS n FROM nexora_automation_events").fetchone()["n"]
    items = []
    for row in rows:
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json"))
        items.append(item)
    return {"items": items, "total_count": int(count), "append_only": True}


def reserve_paper_attempt(*, candidate_key: str, candidate_id: str, provider_id: str,
                          broker_label: str, symbol: str, direction: str,
                          payload: dict | None = None) -> tuple[bool, str]:
    ensure_automation_schema()
    attempt_id = str(uuid4())
    now = utc_now()
    with db_session() as conn:
        cursor = conn.execute(
            """INSERT OR IGNORE INTO nexora_paper_automation_attempts
               (attempt_id,candidate_key,candidate_id,provider_id,broker_label,symbol,direction,
                status,reason,order_id,position_id,created_at,updated_at,payload_json)
               VALUES(?,?,?,?,?,?,?,'CLAIMED',NULL,NULL,NULL,?,?,?)""",
            (attempt_id, candidate_key, candidate_id, provider_id, broker_label, symbol,
             direction, now, now, json.dumps(payload or {}, sort_keys=True)),
        )
        if cursor.rowcount == 1:
            return True, attempt_id
        existing = conn.execute(
            "SELECT attempt_id FROM nexora_paper_automation_attempts WHERE candidate_key=?",
            (candidate_key,),
        ).fetchone()
        return False, str(existing["attempt_id"]) if existing else ""


def finish_paper_attempt(attempt_id: str, status: str, *, reason: str | None = None,
                         order_id: str | None = None, position_id: str | None = None,
                         payload: dict | None = None) -> None:
    ensure_automation_schema()
    with db_session() as conn:
        row = conn.execute(
            "SELECT payload_json FROM nexora_paper_automation_attempts WHERE attempt_id=?",
            (attempt_id,),
        ).fetchone()
        if not row:
            raise ValueError("Paper automation attempt not found")
        prior = json.loads(row["payload_json"])
        prior.update(payload or {})
        conn.execute(
            """UPDATE nexora_paper_automation_attempts
               SET status=?,reason=?,order_id=COALESCE(?,order_id),
                   position_id=COALESCE(?,position_id),updated_at=?,payload_json=?
               WHERE attempt_id=?""",
            (status, reason, order_id, position_id, utc_now(), json.dumps(prior, sort_keys=True), attempt_id),
        )


def count_filled_attempts_since(since: str) -> int:
    ensure_automation_schema()
    with db_session() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM nexora_paper_automation_attempts WHERE status IN ('FILLED_PROTECTED','CLOSED_PROTECTION_FAILURE','CRITICAL_UNPROTECTED_POSITION') AND created_at>=?",
            (since,),
        ).fetchone()
    return int(row["n"])


def list_paper_attempts(limit: int = 100) -> list[dict]:
    ensure_automation_schema()
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM nexora_paper_automation_attempts ORDER BY created_at DESC LIMIT ?",
            (max(1, min(int(limit), 500)),),
        ).fetchall()
    return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]


def save_historical_replay(config: dict, summary: dict, trades: list, symbol_results: list) -> str:
    ensure_automation_schema()
    replay_id = str(uuid4())
    with db_session() as conn:
        conn.execute(
            """INSERT INTO nexora_historical_trade_replays
               (replay_id,created_at,config_json,summary_json,trades_json,symbol_results_json)
               VALUES(?,?,?,?,?,?)""",
            (replay_id, utc_now(), json.dumps(config, sort_keys=True),
             json.dumps(summary, sort_keys=True), json.dumps(trades, sort_keys=True),
             json.dumps(symbol_results, sort_keys=True)),
        )
    return replay_id


def list_historical_replays(limit: int = 20) -> list[dict]:
    ensure_automation_schema()
    with db_session() as conn:
        rows = conn.execute(
            "SELECT replay_id,created_at,config_json,summary_json FROM nexora_historical_trade_replays ORDER BY created_at DESC LIMIT ?",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    return [{"replay_id": row["replay_id"], "created_at": row["created_at"],
             "config": json.loads(row["config_json"]), "summary": json.loads(row["summary_json"])}
            for row in rows]


def get_historical_replay(replay_id: str) -> dict | None:
    ensure_automation_schema()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM nexora_historical_trade_replays WHERE replay_id=?", (replay_id,)
        ).fetchone()
    if not row:
        return None
    return {"replay_id": row["replay_id"], "created_at": row["created_at"],
            "config": json.loads(row["config_json"]), "summary": json.loads(row["summary_json"]),
            "trades": json.loads(row["trades_json"]),
            "symbol_results": json.loads(row["symbol_results_json"])}


def save_forward_assessment(report: dict, provider_id: str | None = None,
                            broker_label: str | None = None) -> str:
    ensure_automation_schema()
    assessment_id = str(uuid4())
    with db_session() as conn:
        conn.execute(
            "INSERT INTO nexora_paper_forward_assessments(assessment_id,created_at,provider_id,broker_label,report_json) VALUES(?,?,?,?,?)",
            (assessment_id, utc_now(), provider_id, broker_label, json.dumps(report, sort_keys=True)),
        )
    return assessment_id


def latest_forward_assessment() -> dict | None:
    ensure_automation_schema()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM nexora_paper_forward_assessments ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    if not row:
        return None
    return {"assessment_id": row["assessment_id"], "created_at": row["created_at"],
            "provider_id": row["provider_id"], "broker_label": row["broker_label"],
            "report": json.loads(row["report_json"])}
