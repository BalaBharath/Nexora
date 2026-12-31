from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from ..core.database import db_session
from ..domain.instruments import get_instrument, validate_timeframe
from .event_store import utc_now

POLICIES = {
    "PUBLIC_INFORMATION_REPLAY": ("public_available_at", "PUBLIC_TIMESTAMP_DECLARED"),
    "NEXORA_OBSERVED_REPLAY": ("observed_at", None),
    "SOURCE_TIMESTAMP_RECONSTRUCTION": ("source_available_at", None),
}


def _dt(value: str | datetime, *, field: str = "timestamp") -> str:
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field} must be an ISO-8601 timestamp with timezone") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone; naive timestamps are not accepted")
    return parsed.astimezone(timezone.utc).isoformat()


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _available(row: dict[str, Any], policy: str) -> str | None:
    if policy not in POLICIES:
        raise ValueError(f"Unsupported availability policy: {policy}")
    column, required_status = POLICIES[policy]
    if required_status and row.get("availability_status") != required_status:
        return None
    return row.get(column)


def record_fact(*, fact_key: str, fact_type: str, scope: str | None, event_time: str,
                published_at: str | None, public_available_at: str | None,
                source_available_at: str | None, source_id: str, source_name: str,
                source_revision: str | None, revision: int, payload: dict[str, Any]) -> dict[str, Any]:
    if not fact_key.strip() or not source_name.strip() or not source_id.strip():
        raise ValueError("fact_key, source_id and source_name are required")
    if revision < 1:
        raise ValueError("revision must be >= 1")
    event_time = _dt(event_time, field="event_time")
    published_at = _dt(published_at, field="published_at") if published_at else None
    public_available_at = _dt(public_available_at, field="public_available_at") if public_available_at else None
    source_available_at = _dt(source_available_at, field="source_available_at") if source_available_at else None
    if public_available_at and published_at and public_available_at < published_at:
        raise ValueError("public_available_at cannot precede published_at")
    status = "PUBLIC_TIMESTAMP_DECLARED" if public_available_at else "SOURCE_TIMESTAMP_RECONSTRUCTED" if source_available_at else "UNKNOWN"
    ingested_at = utc_now()
    payload_json = _canonical(payload)
    fact_body = {"fact_key": fact_key, "fact_type": fact_type, "scope": scope,
                 "event_time": event_time, "published_at": published_at,
                 "public_available_at": public_available_at, "source_available_at": source_available_at,
                 "source_id": source_id, "source_name": source_name,
                 "source_revision": source_revision, "revision": revision, "payload": payload}
    digest = hashlib.sha256(_canonical(fact_body).encode("utf-8")).hexdigest()
    fact_id = str(uuid4())
    with db_session() as conn:
        latest = conn.execute("SELECT MAX(revision) AS revision FROM pit_facts WHERE fact_key=?", (fact_key,)).fetchone()["revision"]
        existing = conn.execute("SELECT fact_id,payload_sha256 FROM pit_facts WHERE fact_key=? AND revision=?", (fact_key, revision)).fetchone()
        if existing:
            if existing["payload_sha256"] != digest:
                raise ValueError("This fact revision already exists with different content; append a new revision")
            return {"fact_id": existing["fact_id"], "inserted": False, "deduplicated": True, "availability_status": status}
        if revision != (int(latest or 0) + 1):
            raise ValueError(f"Fact revisions must be appended in order; next revision is {int(latest or 0) + 1}")
        previous = conn.execute("SELECT fact_id FROM pit_facts WHERE fact_key=? ORDER BY revision DESC LIMIT 1", (fact_key,)).fetchone()
        conn.execute("""INSERT INTO pit_facts
        (fact_id,fact_key,fact_type,scope,event_time,published_at,public_available_at,source_available_at,
         observed_at,ingested_at,source_id,source_name,source_revision,revision,supersedes_fact_id,
         availability_status,payload_sha256,payload_json)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            fact_id, fact_key, fact_type, scope, event_time, published_at, public_available_at,
            source_available_at, ingested_at, ingested_at, source_id, source_name, source_revision,
            revision, previous["fact_id"] if previous else None, status, digest, payload_json,
        ))
    return {"fact_id": fact_id, "inserted": True, "deduplicated": False, "availability_status": status,
            "observed_at": ingested_at, "ingested_at": ingested_at}


def list_facts_as_of(as_of: str, policy: str, *, limit: int = 500,
                     fact_type: str | None = None, scope: str | None = None) -> list[dict[str, Any]]:
    cutoff = _dt(as_of, field="as_of")
    if policy not in POLICIES:
        raise ValueError(f"Unsupported availability policy: {policy}")
    with db_session() as conn:
        clauses, args = [], []
        if fact_type:
            clauses.append("fact_type=?"); args.append(fact_type)
        if scope:
            clauses.append("(scope=? OR scope IS NULL)"); args.append(scope)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = conn.execute("SELECT * FROM pit_facts" + where + " ORDER BY fact_key,revision", args).fetchall()
    latest: dict[str, dict[str, Any]] = {}
    for raw in rows:
        row = dict(raw)
        available = _available(row, policy)
        if not available or available > cutoff:
            continue
        current = latest.get(row["fact_key"])
        if current is None or (int(row["revision"]), available) > (int(current["revision"]), current["available_at"]):
            row["available_at"] = available
            row["payload"] = json.loads(row.pop("payload_json"))
            latest[row["fact_key"]] = row
    result = sorted(latest.values(), key=lambda item: (item["available_at"], item["fact_id"]))
    return result[-max(1, min(int(limit), 2000)):]


def record_bar(*, symbol: str, timeframe: str, bar_open_time: str, bar_close_time: str,
               open_price: float, high_price: float, low_price: float, close_price: float,
               volume: float, source_id: str, source_name: str, source_available_at: str | None,
               public_available_at: str | None, revision: int = 1, tick_count: int = 0) -> dict[str, Any]:
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown Forex research pair: {symbol}")
    validate_timeframe(timeframe)
    opened, closed = _dt(bar_open_time, field="bar_open_time"), _dt(bar_close_time, field="bar_close_time")
    if closed <= opened:
        raise ValueError("bar_close_time must be later than bar_open_time")
    source_available_at = _dt(source_available_at, field="source_available_at") if source_available_at else None
    public_available_at = _dt(public_available_at, field="public_available_at") if public_available_at else None
    for name, value in (("source_available_at", source_available_at), ("public_available_at", public_available_at)):
        if value and value < closed:
            raise ValueError(f"{name} cannot precede completed bar close")
    prices = [float(open_price), float(high_price), float(low_price), float(close_price)]
    if min(prices) <= 0 or float(volume) < 0 or int(tick_count) < 0 or prices[1] < max(prices[0], prices[3], prices[2]) or prices[2] > min(prices[0], prices[3], prices[1]):
        raise ValueError("Invalid OHLC values, volume or tick_count")
    if revision < 1:
        raise ValueError("revision must be >= 1")
    status = "PUBLIC_TIMESTAMP_DECLARED" if public_available_at else "SOURCE_TIMESTAMP_RECONSTRUCTED" if source_available_at else "UNKNOWN"
    observed = utc_now()
    bar = {"symbol": symbol, "timeframe": timeframe, "bar_open_time": opened, "bar_close_time": closed,
           "open": prices[0], "high": prices[1], "low": prices[2], "close": prices[3], "volume": float(volume), "tick_count": int(tick_count),
           "source_id": source_id, "source_name": source_name, "source_available_at": source_available_at,
           "public_available_at": public_available_at, "availability_status": status, "revision": revision}
    # Hash source content only: a repeated import must remain idempotent even
    # though the server's newly assigned observed_at would be different.
    digest = hashlib.sha256(_canonical(bar).encode("utf-8")).hexdigest()
    bar_id = str(uuid4())
    with db_session() as conn:
        existing = conn.execute("SELECT bar_id,payload_sha256 FROM pit_bars WHERE symbol=? AND timeframe=? AND source_name=? AND bar_open_time=? AND revision=?",
                                (symbol, timeframe, source_name, opened, revision)).fetchone()
        if existing:
            if existing["payload_sha256"] != digest:
                raise ValueError("This bar revision already exists with different content; append a new revision")
            return {"bar_id": existing["bar_id"], "inserted": False, "deduplicated": True, "availability_status": status}
        latest = conn.execute("SELECT MAX(revision) AS revision FROM pit_bars WHERE symbol=? AND timeframe=? AND source_name=? AND bar_open_time=?",
                              (symbol, timeframe, source_name, opened)).fetchone()["revision"]
        if revision != int(latest or 0) + 1:
            raise ValueError(f"Bar revisions must be appended in order; next revision is {int(latest or 0) + 1}")
        previous = conn.execute("SELECT bar_id FROM pit_bars WHERE symbol=? AND timeframe=? AND source_name=? AND bar_open_time=? ORDER BY revision DESC LIMIT 1",
                                (symbol, timeframe, source_name, opened)).fetchone()
        conn.execute("""INSERT INTO pit_bars
        (bar_id,symbol,timeframe,bar_open_time,bar_close_time,open,high,low,close,volume,tick_count,source_id,source_name,
         source_available_at,public_available_at,observed_at,ingested_at,availability_status,revision,
         supersedes_bar_id,payload_sha256)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            bar_id, symbol, timeframe, opened, closed, *prices, float(volume), int(tick_count), source_id, source_name,
            source_available_at, public_available_at, observed, observed, status, revision,
            previous["bar_id"] if previous else None, digest,
        ))
    return {"bar_id": bar_id, "inserted": True, "deduplicated": False, "availability_status": status,
            "observed_at": observed, "ingested_at": observed}


def import_bars_csv(content: bytes, symbol: str, timeframe: str, source_id: str, source_name: str) -> dict[str, Any]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text))
    required = {"timestamp", "bar_close_time", "open", "high", "low", "close"}
    headers = {str(x).strip().lower() for x in (reader.fieldnames or [])}
    if not required.issubset(headers):
        raise ValueError("PIT CSV requires timestamp,bar_close_time,open,high,low,close; source_available_at and public_available_at are optional")
    parsed_rows = []
    for line, raw in enumerate(reader, 2):
        row = {str(k).strip().lower(): v for k, v in raw.items() if k}
        try:
            parsed_rows.append({
                "line": line, "bar_open_time": _dt(row["timestamp"], field=f"line {line} timestamp"),
                "bar_close_time": _dt(row["bar_close_time"], field=f"line {line} bar_close_time"),
                "open_price": float(row["open"]), "high_price": float(row["high"]),
                "low_price": float(row["low"]), "close_price": float(row["close"]),
                "volume": float(row.get("volume") or 0),
                "source_available_at": _dt(row["source_available_at"], field=f"line {line} source_available_at") if row.get("source_available_at") else None,
                "public_available_at": _dt(row["public_available_at"], field=f"line {line} public_available_at") if row.get("public_available_at") else None,
                "revision": int(row.get("revision") or 1), "tick_count": int(row.get("tick_count") or 0),
            })
        except Exception as exc:
            raise ValueError(f"Invalid PIT CSV row at line {line}: {exc}") from exc
    if not parsed_rows:
        raise ValueError("PIT CSV contains no data rows")
    # Validate the full file before writing any row, so malformed batches do
    # not leave a partially imported point-in-time archive.
    keys = set()
    for row in parsed_rows:
        if row["bar_close_time"] <= row["bar_open_time"]:
            raise ValueError(f"Invalid row {row['line']}: bar_close_time must follow timestamp")
        if min(row["open_price"], row["high_price"], row["low_price"], row["close_price"]) <= 0 or row["volume"] < 0:
            raise ValueError(f"Invalid row {row['line']}: prices must be positive and volume non-negative")
        if row["high_price"] < max(row["open_price"], row["close_price"], row["low_price"]) or row["low_price"] > min(row["open_price"], row["close_price"], row["high_price"]):
            raise ValueError(f"Invalid row {row['line']}: OHLC relationship is invalid")
        for name in ("source_available_at", "public_available_at"):
            value = row[name]
            if value and value < row["bar_close_time"]:
                raise ValueError(f"Invalid row {row['line']}: {name} cannot precede the completed bar close")
        identity = row["bar_open_time"]
        if identity in keys:
            raise ValueError(f"Duplicate bar timestamp in PIT CSV at row {row['line']}; import revisions in separate append-only updates")
        keys.add(identity)
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown Forex research pair: {symbol}")
    validate_timeframe(timeframe)
    if not source_id.strip() or not source_name.strip():
        raise ValueError("source_id and source_name are required")
    # Preflight every row, including duplicate content hashes, before the first
    # write. This prevents a bad last row from leaving a half-imported batch.
    with db_session() as conn:
        for row in parsed_rows:
            status = "PUBLIC_TIMESTAMP_DECLARED" if row["public_available_at"] else "SOURCE_TIMESTAMP_RECONSTRUCTED" if row["source_available_at"] else "UNKNOWN"
            body = {"symbol": symbol, "timeframe": timeframe, "bar_open_time": row["bar_open_time"],
                    "bar_close_time": row["bar_close_time"], "open": row["open_price"],
                    "high": row["high_price"], "low": row["low_price"], "close": row["close_price"],
                    "volume": row["volume"], "tick_count": row["tick_count"], "source_id": source_id, "source_name": source_name,
                    "source_available_at": row["source_available_at"],
                    "public_available_at": row["public_available_at"], "availability_status": status,
                    "revision": row["revision"]}
            expected_hash = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
            existing = conn.execute("SELECT payload_sha256 FROM pit_bars WHERE symbol=? AND timeframe=? AND source_name=? AND bar_open_time=? AND revision=?",
                                    (symbol, timeframe, source_name, row["bar_open_time"], row["revision"])).fetchone()
            if existing:
                if existing["payload_sha256"] != expected_hash:
                    raise ValueError(f"Invalid row {row['line']}: this bar revision already exists with different content")
                continue
            latest = conn.execute("SELECT MAX(revision) AS revision FROM pit_bars WHERE symbol=? AND timeframe=? AND source_name=? AND bar_open_time=?",
                                  (symbol, timeframe, source_name, row["bar_open_time"])).fetchone()["revision"]
            if row["revision"] != int(latest or 0) + 1:
                raise ValueError(f"Invalid row {row['line']}: bar revisions must be appended in order; next revision is {int(latest or 0) + 1}")
    inserted = deduplicated = 0
    for row in parsed_rows:
        result = record_bar(symbol=symbol, timeframe=timeframe, source_id=source_id, source_name=source_name,
                            **{key: value for key, value in row.items() if key != "line"})
        inserted += int(result["inserted"])
        deduplicated += int(result["deduplicated"])
    return {"symbol": symbol, "timeframe": timeframe, "source_id": source_id,
            "source_name": source_name, "rows_received": len(parsed_rows),
            "rows_inserted": inserted, "duplicates_ignored": deduplicated,
            "csv_sha256": hashlib.sha256(content).hexdigest(),
            "availability_note": "Observed time is assigned by Nexora at ingestion. Source/public replay requires the corresponding explicit timestamp column."}


def read_bars_as_of(symbol: str, timeframe: str, as_of: str, policy: str,
                    source_name: str | None = None, limit: int = 2000) -> list[dict[str, Any]]:
    cutoff = _dt(as_of, field="as_of")
    if policy not in POLICIES:
        raise ValueError(f"Unsupported availability policy: {policy}")
    column, required_status = POLICIES[policy]
    clauses = ["symbol=?", "timeframe=?", "bar_close_time<=?", f"{column} IS NOT NULL", f"{column}<=?"]
    args: list[Any] = [symbol.upper().replace("/", ""), timeframe, cutoff, cutoff]
    if required_status:
        clauses.append("availability_status=?"); args.append(required_status)
    if source_name:
        clauses.append("source_name=?"); args.append(source_name)
    with db_session() as conn:
        providers = conn.execute("SELECT DISTINCT source_name FROM pit_bars WHERE " + " AND ".join(clauses), args).fetchall()
        if not source_name and len(providers) > 1:
            raise ValueError(f"Multiple source archives exist for {symbol} {timeframe}; select source_name explicitly to prevent provider blending")
        rows = conn.execute("SELECT * FROM pit_bars WHERE " + " AND ".join(clauses) + " ORDER BY bar_open_time,revision", args).fetchall()
    latest: dict[str, dict[str, Any]] = {}
    for raw in rows:
        item = dict(raw)
        item["timestamp"] = item["bar_open_time"]
        item["source"] = item["source_name"]
        item["quality"] = "VALID"
        key = item["bar_open_time"]
        current = latest.get(key)
        available = item[column]
        if current is None or (int(item["revision"]), available) > (int(current["revision"]), current["available_at"]):
            item["available_at"] = available
            latest[key] = item
    result = sorted(latest.values(), key=lambda x: x["bar_close_time"])
    return result[-max(2, min(int(limit), 2000)):]


def get_point_in_time_summary() -> dict[str, Any]:
    with db_session() as conn:
        facts = conn.execute("SELECT COUNT(*) AS n FROM pit_facts").fetchone()["n"]
        bars = conn.execute("SELECT COUNT(*) AS n FROM pit_bars").fetchone()["n"]
        sources = conn.execute("SELECT DISTINCT source_name FROM pit_bars ORDER BY source_name").fetchall()
        statuses = conn.execute("SELECT availability_status,COUNT(*) AS n FROM pit_bars GROUP BY availability_status").fetchall()
        fact_statuses = conn.execute("SELECT availability_status,COUNT(*) AS n FROM pit_facts GROUP BY availability_status").fetchall()
    return {"facts": int(facts), "bars": int(bars), "sources": [x["source_name"] for x in sources],
            "bar_availability": {x["availability_status"]: int(x["n"]) for x in statuses},
            "fact_availability": {x["availability_status"]: int(x["n"]) for x in fact_statuses},
            "policies": list(POLICIES), "legacy_data_included": False}


def import_tick_archive_range(symbol: str, timeframe: str, start_date: str, end_date: str,
                               provider_id: str = "dukascopy_s3", source_delay_seconds: float = 1.0) -> dict[str, Any]:
    """Copy verified Build 0.7 tick-derived mid bars into the PIT store.

    Source availability is explicitly reconstructed as bucket close plus the
    caller-selected delay. It is not treated as historical Nexora observation.
    """
    from datetime import date, timedelta
    from .tick_bars import read_tick_bars

    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as exc:
        raise ValueError("start_date and end_date must use YYYY-MM-DD") from exc
    if end < start:
        raise ValueError("end_date must be on or after start_date")
    if (end - start).days + 1 > 365:
        raise ValueError("Tick archive point-in-time import is limited to 365 calendar days")
    delay = float(source_delay_seconds)
    if delay < 0 or delay > 3600:
        raise ValueError("source_delay_seconds must be between 0 and 3600")
    symbol = symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol):
        raise ValueError(f"Unknown Forex research pair: {symbol}")
    validate_timeframe(timeframe)
    provider_id = str(provider_id).strip()
    if not provider_id or len(provider_id) > 80:
        raise ValueError("provider_id must contain 1 to 80 characters")
    rows = read_tick_bars(symbol, timeframe, start, end, limit=10_000,
                          provider_id=provider_id, require_complete=True)
    if not rows:
        return {"symbol": symbol, "timeframe": timeframe, "provider_id": provider_id,
                "rows_received": 0, "rows_inserted": 0, "duplicates_ignored": 0,
                "note": "No complete derived tick bars were found in this provider/date window."}
    inserted = duplicates = 0
    for row in rows:
        close_dt = datetime.fromtimestamp(int(row["bucket_end_ts_ms"]) / 1000, tz=timezone.utc)
        open_dt = datetime.fromtimestamp(int(row["bucket_start_ts_ms"]) / 1000, tz=timezone.utc)
        available_dt = close_dt + timedelta(seconds=delay)
        result = record_bar(
            symbol=symbol, timeframe=timeframe, bar_open_time=open_dt.isoformat(),
            bar_close_time=close_dt.isoformat(), open_price=float(row["mid_open"]),
            high_price=float(row["mid_high"]), low_price=float(row["mid_low"]),
            close_price=float(row["mid_close"]), volume=0.0, tick_count=int(row.get("tick_count") or 0),
            source_id=f"{provider_id}:mid", source_name=provider_id,
            source_available_at=available_dt.isoformat(), public_available_at=None, revision=1,
        )
        inserted += int(result["inserted"])
        duplicates += int(result["deduplicated"])
    return {"symbol": symbol, "timeframe": timeframe, "provider_id": provider_id,
            "rows_received": len(rows), "rows_inserted": inserted, "duplicates_ignored": duplicates,
            "source_delay_seconds": delay,
            "availability_policy": "SOURCE_TIMESTAMP_RECONSTRUCTION",
            "note": "Uses mid OHLC. Availability is reconstructed as UTC bar close plus the selected delay; actual Nexora observed time remains separately recorded at import."}
