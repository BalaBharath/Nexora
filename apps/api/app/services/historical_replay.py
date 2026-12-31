from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from ..core.database import db_session
from .event_store import utc_now
from .orchestrator import run_scan
from .point_in_time import POLICIES, _dt, list_facts_as_of, read_bars_as_of
from ..domain.instruments import get_instrument, validate_timeframe


def _replay_times(symbols: list[str], timeframe: str, start_at: str, end_at: str,
                  policy: str, source_name: str | None, max_steps: int) -> list[str]:
    if policy not in POLICIES:
        raise ValueError(f"Unsupported availability policy: {policy}")
    column, required_status = POLICIES[policy]
    placeholders = ",".join("?" for _ in symbols)
    clauses = [f"symbol IN ({placeholders})", "timeframe=?", "bar_close_time>=?", "bar_close_time<=?", f"{column} IS NOT NULL"]
    args: list[object] = [*symbols, timeframe, start_at, end_at]
    if required_status:
        clauses.append("availability_status=?"); args.append(required_status)
    if source_name:
        clauses.append("source_name=?"); args.append(source_name)
    with db_session() as conn:
        providers = conn.execute("SELECT DISTINCT source_name FROM pit_bars WHERE " + " AND ".join(clauses), args).fetchall()
        if not source_name and len(providers) > 1:
            raise ValueError("More than one provider is present in this replay window. Specify source_name; Nexora will not blend OTC Forex feeds.")
        rows = conn.execute(f"SELECT bar_close_time,{column} AS available_at FROM pit_bars WHERE " + " AND ".join(clauses), args).fetchall()
        fact_clauses = [f"{column} IS NOT NULL", f"{column}>=?", f"{column}<=?"]
        fact_args: list[object] = [start_at, end_at]
        if required_status:
            fact_clauses.append("availability_status=?")
            fact_args.append(required_status)
        fact_rows = conn.execute(f"SELECT {column} AS available_at FROM pit_facts WHERE " + " AND ".join(fact_clauses), fact_args).fetchall()
    # Run at both completed/available bar instants and newly available fact
    # instants. This means an event published between candles enters the next
    # decision snapshot at its own availability time.
    # Include the replay window boundaries whenever the window contains at
    # least one eligible temporal record. This guarantees an initial snapshot
    # before an in-window publication and a final snapshot at the requested
    # end, even when no bar closes exactly on either boundary.
    if rows or fact_rows:
        time_points = {start_at, end_at}
    else:
        time_points = set()
    time_points.update(max(row["bar_close_time"], row["available_at"]) for row in rows)
    time_points.update(row["available_at"] for row in fact_rows)
    selected = sorted(value for value in time_points if start_at <= value <= end_at)
    if len(selected) > max_steps:
        raise ValueError(f"Replay needs {len(selected)} evaluation points, above the configured max_steps={max_steps}. Narrow the date range or use a higher timeframe.")
    return selected


def run_historical_replay(*, symbols: list[str], timeframe: str, start_at: str, end_at: str,
                          availability_policy: str, source_name: str | None = None,
                          estimated_cost_bps: float = 4.0, max_steps: int = 1000) -> dict:
    symbols = [str(x).upper().replace("/", "").strip() for x in symbols]
    if not symbols or len(symbols) > 7 or len(set(symbols)) != len(symbols):
        raise ValueError("Select between one and seven unique active Forex pairs")
    invalid = [symbol for symbol in symbols if not get_instrument(symbol)]
    if invalid:
        raise ValueError(f"Replay symbols are outside the active Forex universe: {', '.join(invalid)}")
    validate_timeframe(timeframe)
    if availability_policy not in POLICIES:
        raise ValueError(f"availability_policy must be one of {', '.join(POLICIES)}")
    start_at, end_at = _dt(start_at, field="start_at"), _dt(end_at, field="end_at")
    if start_at >= end_at:
        raise ValueError("start_at must be earlier than end_at")
    if not 0 <= estimated_cost_bps <= 1000:
        raise ValueError("estimated_cost_bps must be between 0 and 1000")
    if not 1 <= int(max_steps) <= 1000:
        raise ValueError("max_steps must be between 1 and 1000 to bound local CPU and SQLite work")
    times = _replay_times(symbols, timeframe, start_at, end_at, availability_policy, source_name, int(max_steps))
    session_id = str(uuid4())
    created = utc_now()
    config = {"symbols": symbols, "timeframe": timeframe, "start_at": start_at, "end_at": end_at,
              "availability_policy": availability_policy, "source_name": source_name,
              "estimated_cost_bps": estimated_cost_bps, "max_steps": int(max_steps),
              "engine": "shared_orchestrator", "version": "0.8.0", "strategy_version": "ema-rsi-baselines.v1"}
    with db_session() as conn:
        conn.execute("""INSERT INTO replay_sessions
        (session_id,status,created_at,started_at,availability_policy,source_name,timeframe,symbols_json,
         start_at,end_at,config_json,result_json)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (session_id, "RUNNING", created, created, availability_policy,
            source_name, timeframe, json.dumps(symbols), start_at, end_at, json.dumps(config, sort_keys=True), "{}"))
    decisions = []
    try:
        for simulated_at in times:
            bars_by_symbol: dict[str, list[dict]] = {}
            bar_ids: list[str] = []
            for symbol in symbols:
                bars = read_bars_as_of(symbol, timeframe, simulated_at, availability_policy, source_name, limit=2000)
                bars_by_symbol[symbol] = bars
                bar_ids.extend(item["bar_id"] for item in bars)
            facts = list_facts_as_of(simulated_at, availability_policy, limit=500)
            fact_ids = [item["fact_id"] for item in facts]
            snapshot_payload = {"simulated_at": simulated_at,
                                "availability_policy": availability_policy,
                                "bar_ids": sorted(bar_ids), "fact_ids": sorted(fact_ids)}
            snapshot_hash = hashlib.sha256(json.dumps(snapshot_payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            snapshot_id = str(uuid4())
            point_context = {"snapshot_id": snapshot_id, "snapshot_sha256": snapshot_hash,
                             "availability_policy": availability_policy, "simulated_at": simulated_at,
                             "bar_ids": sorted(bar_ids), "fact_ids": sorted(fact_ids),
                             "fact_count": len(facts),
                             "facts": [{"fact_id": f["fact_id"], "fact_type": f["fact_type"],
                                        "scope": f["scope"], "available_at": f["available_at"],
                                        "payload": f["payload"]} for f in facts]}
            with db_session() as conn:
                conn.execute("""INSERT INTO replay_snapshots
                (snapshot_id,session_id,simulated_at,availability_policy,snapshot_sha256,bar_ids_json,fact_ids_json,created_at)
                VALUES(?,?,?,?,?,?,?,?)""", (snapshot_id, session_id, simulated_at, availability_policy,
                    snapshot_hash, json.dumps(sorted(bar_ids)), json.dumps(sorted(fact_ids)), utc_now()))
            scan = run_scan(symbols=symbols, timeframe=timeframe, estimated_cost_bps=estimated_cost_bps,
                            bars_by_symbol=bars_by_symbol, simulation_time=simulated_at,
                            point_in_time_context=point_context)
            decision = scan["decision"]
            with db_session() as conn:
                conn.execute("""INSERT INTO replay_steps
                (step_id,session_id,simulated_at,snapshot_id,trace_id,action,symbol,candidate_id,
                 fact_count,bar_count,decision_json,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (str(uuid4()), session_id, simulated_at, snapshot_id,
                    scan["trace_id"], decision["action"], decision.get("symbol"), decision.get("candidate_id"),
                    len(fact_ids), len(bar_ids), json.dumps(decision, sort_keys=True), utc_now()))
            decisions.append({"simulated_at": simulated_at, "action": decision["action"],
                              "symbol": decision.get("symbol"), "candidate_id": decision.get("candidate_id"),
                              "trace_id": scan["trace_id"], "snapshot_id": snapshot_id,
                              "fact_count": len(fact_ids), "bar_count": len(bar_ids),
                              "eligible_candidates": len(scan["ranked_candidates"]),
                              "rejected_candidates": len(scan["rejected_candidates"])})
        result = {"session_id": session_id, "status": "COMPLETED", "steps": len(decisions),
                  "no_trade_steps": sum(1 for x in decisions if x["action"] == "NO_TRADE"),
                  "availability_policy": availability_policy, "decisions": decisions,
                  "note": "Decision replay only. No orders or fills were simulated."}
        with db_session() as conn:
            conn.execute("UPDATE replay_sessions SET status='COMPLETED',finished_at=?,result_json=? WHERE session_id=?",
                         (utc_now(), json.dumps(result, sort_keys=True), session_id))
        return result
    except Exception as exc:
        with db_session() as conn:
            conn.execute("UPDATE replay_sessions SET status='FAILED',finished_at=?,error=? WHERE session_id=?",
                         (utc_now(), str(exc)[:2000], session_id))
        raise


def list_replay_sessions(limit: int = 30) -> list[dict]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM replay_sessions ORDER BY created_at DESC LIMIT ?", (max(1, min(int(limit), 100)),)).fetchall()
    items = []
    for raw in rows:
        item = dict(raw)
        item["symbols"] = json.loads(item.pop("symbols_json"))
        item["config"] = json.loads(item.pop("config_json"))
        item["result"] = json.loads(item.pop("result_json"))
        items.append(item)
    return items


def get_replay_session(session_id: str) -> dict | None:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM replay_sessions WHERE session_id=?", (session_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["symbols"] = json.loads(item.pop("symbols_json"))
    item["config"] = json.loads(item.pop("config_json"))
    item["result"] = json.loads(item.pop("result_json"))
    return item


def list_replay_steps(session_id: str, limit: int = 500) -> list[dict]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM replay_steps WHERE session_id=? ORDER BY simulated_at LIMIT ?",
                            (session_id, max(1, min(int(limit), 1000)))).fetchall()
    return [{**dict(x), "decision": json.loads(x["decision_json"])} for x in rows]
