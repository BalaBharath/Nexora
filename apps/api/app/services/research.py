from uuid import uuid4
import json
from .event_store import utc_now
from ..core.database import db_session

def create_experiment(name,hypothesis,notes=""):
    item={"experiment_id":str(uuid4()),"created_at":utc_now(),"name":name,"hypothesis":hypothesis,"status":"PROPOSED","metrics":{},"notes":notes}
    with db_session() as conn: conn.execute("INSERT INTO research_experiments VALUES(?,?,?,?,?,?,?)",(item["experiment_id"],item["created_at"],name,hypothesis,"PROPOSED",json.dumps({}),notes))
    return item

def list_experiments():
    with db_session() as conn: rows=conn.execute("SELECT * FROM research_experiments ORDER BY created_at DESC LIMIT 200").fetchall()
    return [{**dict(x),"metrics":json.loads(x["metrics_json"])} for x in rows]

def list_models():
    with db_session() as conn: rows=conn.execute("SELECT * FROM model_registry ORDER BY created_at DESC LIMIT 100").fetchall()
    return [{**dict(x),"metrics":json.loads(x["metrics_json"])} for x in rows]
