import hashlib, json
from datetime import datetime, timezone
from ..core.database import db_session

def utc_now(): return datetime.now(timezone.utc).isoformat()

def record_event(event_type: str, event_time: str, source: str, payload: dict,
                 symbol: str | None = None, severity: str = "INFO", event_key: str | None = None):
    observed = utc_now()
    body = {"event_type":event_type,"event_time":event_time,"source":source,"payload":payload,"symbol":symbol}
    key = event_key or hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    with db_session() as conn:
        cursor = conn.execute("""INSERT OR IGNORE INTO events
        (event_key,event_type,symbol,event_time,observed_at,source,severity,payload_json)
        VALUES(?,?,?,?,?,?,?,?)""", (key,event_type,symbol,event_time,observed,source,severity,json.dumps(payload,sort_keys=True)))
        inserted = cursor.rowcount == 1
        row = conn.execute("SELECT id FROM events WHERE event_key=?",(key,)).fetchone()
    return {"event_id":row["id"],"event_key":key,"inserted":inserted,"deduplicated":not inserted}

def list_events(limit=100, event_type=None):
    limit=max(1,min(int(limit),1000))
    with db_session() as conn:
        if event_type:
            rows=conn.execute("SELECT * FROM events WHERE event_type=? ORDER BY event_time DESC LIMIT ?",(event_type,limit)).fetchall()
        else:
            rows=conn.execute("SELECT * FROM events ORDER BY event_time DESC LIMIT ?",(limit,)).fetchall()
    return [{**dict(r),"payload":json.loads(r["payload_json"])} for r in rows]
