from uuid import uuid4
import json
from .event_store import utc_now, list_events
from ..core.database import db_session

def save_checkpoint(component,state,data_watermark=None,code_version="0.1.0"):
    item={"checkpoint_id":str(uuid4()),"created_at":utc_now(),"component":component,"state":state,"data_watermark":data_watermark,"code_version":code_version}
    with db_session() as conn: conn.execute("INSERT INTO system_checkpoints VALUES(?,?,?,?,?,?)",(item["checkpoint_id"],item["created_at"],component,json.dumps(state,sort_keys=True),code_version,data_watermark))
    return item

def set_watermark(stream_id,last_event_time,last_sequence=None):
    with db_session() as conn: conn.execute("INSERT INTO stream_watermarks(stream_id,last_event_time,last_sequence,updated_at) VALUES(?,?,?,?) ON CONFLICT(stream_id) DO UPDATE SET last_event_time=excluded.last_event_time,last_sequence=excluded.last_sequence,updated_at=excluded.updated_at",(stream_id,last_event_time,last_sequence,utc_now()))
    return {"stream_id":stream_id,"last_event_time":last_event_time,"last_sequence":last_sequence}

def recovery_status():
    with db_session() as conn:
        watermarks=[dict(x) for x in conn.execute("SELECT * FROM stream_watermarks ORDER BY stream_id").fetchall()]
        checkpoints=[dict(x) for x in conn.execute("SELECT checkpoint_id,created_at,component,code_version,data_watermark FROM system_checkpoints ORDER BY created_at DESC LIMIT 50").fetchall()]
        counts={t:conn.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"] for t in ("bars","events","agent_runs","decisions","opportunities")}
    return {"watermarks":watermarks,"checkpoints":checkpoints,"counts":counts,"provider_gap_fill":"NOT_CONFIGURED","recovery_claim":"Only locally archived records can be replayed; missing upstream history is not fabricated."}

def replay_events(limit=500):
    events=list_events(limit=limit)
    return {"mode":"READ_ONLY_REPLAY","events":events,"replayed_count":len(events),"creates_paper_orders":False,"note":"This returns archived events only. It does not reconstruct unavailable data or execute trades."}
