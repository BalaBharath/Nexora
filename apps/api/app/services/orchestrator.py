import json
from uuid import uuid4
from .market_data import get_bars
from .features import summarize
from .strategies import generate_candidates
from .risk import evaluate_candidate
from .event_store import utc_now, record_event
from .agent_runtime import start_agent_run, finish_agent_run, fail_agent_run
from ..core.database import db_session


def run_scan(symbols=None, timeframe="1h", estimated_cost_bps=4.0,
             bars_by_symbol=None, simulation_time=None, point_in_time_context=None):
    """Run the shared live/replay research pipeline.

    When bars_by_symbol is supplied, every agent in this invocation receives
    data from the caller's immutable point-in-time snapshot. simulation_time
    becomes the logical clock for traces and decisions; it is never used as
    an observed/ingestion timestamp.
    """
    symbols = symbols or ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]
    trace_id = str(uuid4())
    clock = simulation_time or utc_now()
    replay_mode = simulation_time is not None
    snapshot_context = None
    if point_in_time_context:
        snapshot_context = {key: point_in_time_context.get(key) for key in
                            ("snapshot_id", "snapshot_sha256", "availability_policy", "simulated_at",
                             "bar_ids", "fact_ids", "fact_count")}
    root_input = {"symbols": symbols, "timeframe": timeframe, "trace_id": trace_id,
                  "simulation_time": simulation_time, "point_in_time_snapshot": snapshot_context}
    candidates, market_states, rejected = [], [], []
    run_id = start_agent_run("global_orchestrator", None, root_input, at_time=simulation_time)

    for symbol in symbols:
        common = {"symbol": symbol, "timeframe": timeframe,
                  "simulation_time": simulation_time, "point_in_time_snapshot": snapshot_context}
        market_run = start_agent_run("market_data_quality", run_id, common, at_time=simulation_time)
        try:
            bars = (bars_by_symbol or {}).get(symbol, []) if bars_by_symbol is not None else get_bars(symbol, timeframe, limit=2000)
            quality = {"bars": len(bars), "status": "READY" if len(bars) >= 50 else "WARMING_UP" if bars else "NO_DATA"}
            finish_agent_run(market_run, quality, at_time=simulation_time)
        except Exception as exc:
            fail_agent_run(market_run, exc, at_time=simulation_time)
            market_states.append({"symbol": symbol, "status": "AGENT_FAILED", "error": str(exc)[:200]})
            continue

        feature_run = start_agent_run("feature_engine", run_id,
                                      {**common, "bar_count": len(bars)}, at_time=simulation_time)
        try:
            state = summarize(bars)
            finish_agent_run(feature_run, state, at_time=simulation_time)
        except Exception as exc:
            fail_agent_run(feature_run, exc, at_time=simulation_time)
            market_states.append({"symbol": symbol, "status": "AGENT_FAILED", "error": str(exc)[:200]})
            continue
        market_states.append({"symbol": symbol, **state})

        # A historical replay must not create a false observation at wall-clock time.
        if not replay_mode:
            record_event("OBSERVATION", utc_now(), "local_orchestrator",
                         {"trace_id": trace_id, "symbol": symbol, "timeframe": timeframe,
                          "market_state": state}, symbol)

        strategy_run = start_agent_run("strategy_pool", run_id,
                                       {**common, "bar_count": len(bars)}, at_time=simulation_time)
        try:
            generated = generate_candidates(symbol, timeframe, bars, estimated_cost_bps)
            finish_agent_run(strategy_run, {"candidate_count": len(generated)}, at_time=simulation_time)
        except Exception as exc:
            fail_agent_run(strategy_run, exc, at_time=simulation_time)
            continue

        for candidate in generated:
            risk_run = start_agent_run("risk_governor", run_id,
                                       {**common, "candidate_id": candidate["candidate_id"]}, at_time=simulation_time)
            try:
                check = evaluate_candidate(candidate)
                candidate["status"] = "ELIGIBLE" if check["eligible"] else "REJECTED"
                candidate["rejection_reason"] = ";".join(check["reasons"]) or None
                candidate["risk_authority"] = check["authority"]
                finish_agent_run(risk_run, {"eligible": check["eligible"], "reasons": check["reasons"]}, at_time=simulation_time)
            except Exception as exc:
                fail_agent_run(risk_run, exc, at_time=simulation_time)
                candidate["status"] = "REJECTED"
                candidate["rejection_reason"] = "RISK_AGENT_FAILED"
            candidate["trace_id"] = trace_id
            if snapshot_context:
                candidate["point_in_time_snapshot"] = snapshot_context
            candidates.append(candidate)
            if candidate["status"] != "ELIGIBLE":
                rejected.append(candidate)
            with db_session() as conn:
                conn.execute("""INSERT INTO opportunities(candidate_id,created_at,symbol,timeframe,horizon,strategy_id,direction,entry_price,stop_price,target_price,expected_gross_bps,estimated_cost_bps,expected_net_bps,confidence,status,rejection_reason,trace_id,payload_json)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (candidate["candidate_id"], clock, symbol, timeframe, candidate["horizon"], candidate["strategy_id"],
                     candidate["direction"], candidate["entry_price"], candidate["stop_price"], candidate["target_price"],
                     candidate["expected_gross_bps"], candidate["estimated_cost_bps"], candidate["expected_net_bps"],
                     candidate["confidence"], candidate["status"], candidate["rejection_reason"], trace_id,
                     json.dumps(candidate, sort_keys=True)))

    competition_run = start_agent_run("opportunity_competition", run_id,
                                      {"candidate_count": len(candidates), "simulation_time": simulation_time,
                                       "point_in_time_snapshot": snapshot_context}, at_time=simulation_time)
    ranked = sorted([c for c in candidates if c["status"] == "ELIGIBLE"],
                    key=lambda c: (c["expected_net_bps"], c["confidence"]), reverse=True)
    finish_agent_run(competition_run,
                     {"eligible_count": len(ranked), "rejected_count": len(rejected),
                      "top_candidate": ranked[0]["candidate_id"] if ranked else None}, at_time=simulation_time)
    decision = {"decision_id": str(uuid4()), "created_at": clock, "trace_id": trace_id,
                "action": "NO_TRADE" if not ranked else "CANDIDATES_AVAILABLE",
                "symbol": ranked[0]["symbol"] if ranked else None,
                "candidate_id": ranked[0]["candidate_id"] if ranked else None,
                "reason": "No candidate passed hard gates" if not ranked else
                          "Top candidate ranked by expected net edge then confidence; no order was placed"}
    if snapshot_context:
        decision["point_in_time_snapshot"] = snapshot_context
    with db_session() as conn:
        conn.execute("INSERT INTO decisions(decision_id,created_at,trace_id,action,symbol,candidate_id,reason,payload_json) VALUES(?,?,?,?,?,?,?,?)",
                     (decision["decision_id"], clock, trace_id, decision["action"], decision["symbol"],
                      decision["candidate_id"], decision["reason"], json.dumps(decision, sort_keys=True)))
    finish_agent_run(run_id,
                     {"candidates": len(candidates), "eligible": len(ranked), "rejected": len(rejected),
                      "decision": decision}, at_time=simulation_time)
    if not replay_mode:
        record_event("OBSERVATION", utc_now(), "local_orchestrator",
                     {"trace_id": trace_id, "decision": decision, "candidate_count": len(candidates),
                      "no_trade_is_valid": True})
    return {"trace_id": trace_id, "market_states": market_states, "candidates": candidates,
            "ranked_candidates": ranked, "rejected_candidates": rejected, "decision": decision,
            "orders_placed": 0}


def list_decisions(limit=100):
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 1000)),)).fetchall()
    return [dict(x) for x in rows]


def list_opportunities(limit=100):
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM opportunities ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 1000)),)).fetchall()
    return [{**dict(x), "payload": json.loads(x["payload_json"])} for x in rows]
