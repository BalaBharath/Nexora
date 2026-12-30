import json
from uuid import uuid4
from .market_data import get_bars
from .features import summarize
from .strategies import generate_candidates
from .risk import evaluate_candidate
from .event_store import utc_now, record_event
from .agent_runtime import start_agent_run, finish_agent_run, fail_agent_run
from ..core.database import db_session

def run_scan(symbols=None, timeframe="1h", estimated_cost_bps=4.0):
    symbols=symbols or ["EURUSD","GBPUSD","USDJPY","AUDUSD","USDCAD","USDCHF","NZDUSD","XAUUSD"]
    trace_id=str(uuid4()); started=utc_now(); candidates=[]; market_states=[]; rejected=[]
    run_id=start_agent_run("global_orchestrator",None,{"symbols":symbols,"timeframe":timeframe,"trace_id":trace_id})
    for symbol in symbols:
        market_run=start_agent_run("market_data_quality",run_id,{"symbol":symbol,"timeframe":timeframe})
        try:
            bars=get_bars(symbol,timeframe,limit=2000)
            quality={"bars":len(bars),"status":"READY" if len(bars)>=50 else "WARMING_UP" if bars else "NO_DATA"}
            finish_agent_run(market_run,quality)
        except Exception as exc:
            fail_agent_run(market_run,exc); market_states.append({"symbol":symbol,"status":"AGENT_FAILED","error":str(exc)[:200]}); continue
        feature_run=start_agent_run("feature_engine",run_id,{"symbol":symbol,"bar_count":len(bars)})
        try:
            state=summarize(bars); finish_agent_run(feature_run,state)
        except Exception as exc:
            fail_agent_run(feature_run,exc); market_states.append({"symbol":symbol,"status":"AGENT_FAILED","error":str(exc)[:200]}); continue
        market_states.append({"symbol":symbol,**state})
        # Capture market observations regardless of whether the market produced a signal.
        record_event("OBSERVATION",utc_now(),"local_orchestrator",{"trace_id":trace_id,"symbol":symbol,"timeframe":timeframe,"market_state":state},symbol)
        strategy_run=start_agent_run("strategy_pool",run_id,{"symbol":symbol,"timeframe":timeframe,"bar_count":len(bars)})
        try:
            generated=generate_candidates(symbol,timeframe,bars,estimated_cost_bps)
            finish_agent_run(strategy_run,{"candidate_count":len(generated)})
        except Exception as exc:
            fail_agent_run(strategy_run,exc); continue
        for candidate in generated:
            risk_run=start_agent_run("risk_governor",run_id,{"candidate_id":candidate["candidate_id"],"symbol":symbol})
            try:
                check=evaluate_candidate(candidate)
                candidate["status"]="ELIGIBLE" if check["eligible"] else "REJECTED"
                candidate["rejection_reason"]=";".join(check["reasons"]) or None
                candidate["risk_authority"]=check["authority"]
                finish_agent_run(risk_run,{"eligible":check["eligible"],"reasons":check["reasons"]})
            except Exception as exc:
                fail_agent_run(risk_run,exc); candidate["status"]="REJECTED"; candidate["rejection_reason"]="RISK_AGENT_FAILED"
            candidate["trace_id"]=trace_id; candidates.append(candidate)
            if candidate["status"]!="ELIGIBLE": rejected.append(candidate)
            with db_session() as conn:
                conn.execute("""INSERT INTO opportunities(candidate_id,created_at,symbol,timeframe,horizon,strategy_id,direction,entry_price,stop_price,target_price,expected_gross_bps,estimated_cost_bps,expected_net_bps,confidence,status,rejection_reason,trace_id,payload_json)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(candidate["candidate_id"],utc_now(),symbol,timeframe,candidate["horizon"],candidate["strategy_id"],candidate["direction"],candidate["entry_price"],candidate["stop_price"],candidate["target_price"],candidate["expected_gross_bps"],candidate["estimated_cost_bps"],candidate["expected_net_bps"],candidate["confidence"],candidate["status"],candidate["rejection_reason"],trace_id,json.dumps(candidate)))
    competition_run=start_agent_run("opportunity_competition",run_id,{"candidate_count":len(candidates)})
    ranked=sorted([c for c in candidates if c["status"]=="ELIGIBLE"],key=lambda c:(c["expected_net_bps"],c["confidence"]),reverse=True)
    finish_agent_run(competition_run,{"eligible_count":len(ranked),"rejected_count":len(rejected),"top_candidate":ranked[0]["candidate_id"] if ranked else None})
    decision={"decision_id":str(uuid4()),"created_at":utc_now(),"trace_id":trace_id,"action":"NO_TRADE" if not ranked else "CANDIDATES_AVAILABLE","symbol":ranked[0]["symbol"] if ranked else None,"candidate_id":ranked[0]["candidate_id"] if ranked else None,"reason":"No candidate passed hard gates" if not ranked else "Top candidate ranked by expected net edge then confidence; no order was placed"}
    with db_session() as conn:
        conn.execute("INSERT INTO decisions(decision_id,created_at,trace_id,action,symbol,candidate_id,reason,payload_json) VALUES(?,?,?,?,?,?,?,?)",(decision["decision_id"],decision["created_at"],trace_id,decision["action"],decision["symbol"],decision["candidate_id"],decision["reason"],json.dumps(decision)))
    finish_agent_run(run_id,{"candidates":len(candidates),"eligible":len(ranked),"rejected":len(rejected),"decision":decision})
    record_event("OBSERVATION",utc_now(),"local_orchestrator",{"trace_id":trace_id,"decision":decision,"candidate_count":len(candidates),"no_trade_is_valid":True})
    return {"trace_id":trace_id,"market_states":market_states,"candidates":candidates,"ranked_candidates":ranked,"rejected_candidates":rejected,"decision":decision,"orders_placed":0}

def list_decisions(limit=100):
    with db_session() as conn: rows=conn.execute("SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?",(max(1,min(limit,1000)),)).fetchall()
    return [dict(x) for x in rows]

def list_opportunities(limit=100):
    with db_session() as conn: rows=conn.execute("SELECT * FROM opportunities ORDER BY created_at DESC LIMIT ?",(max(1,min(limit,1000)),)).fetchall()
    return [{**dict(x),"payload":json.loads(x["payload_json"])} for x in rows]
