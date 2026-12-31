import json
from uuid import uuid4
from .event_store import utc_now
from ..core.database import db_session


def start_agent_run(agent_id, parent_run_id=None, input_payload=None, at_time=None):
    run_id = str(uuid4())
    started = at_time or utc_now()
    with db_session() as conn:
        conn.execute("INSERT INTO agent_runs(run_id,agent_id,parent_run_id,status,started_at,input_json) VALUES(?,?,?,?,?,?)",
                     (run_id, agent_id, parent_run_id, "RUNNING", started, json.dumps(input_payload or {}, sort_keys=True)))
    return run_id


def finish_agent_run(run_id, output_payload=None, status="SUCCEEDED", at_time=None):
    finished = at_time or utc_now()
    with db_session() as conn:
        row = conn.execute("SELECT started_at FROM agent_runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            return False
        from datetime import datetime
        start, end = datetime.fromisoformat(row["started_at"]), datetime.fromisoformat(finished)
        duration = max(0, (end - start).total_seconds() * 1000)
        conn.execute("UPDATE agent_runs SET status=?,finished_at=?,duration_ms=?,output_json=? WHERE run_id=?",
                     (status, finished, duration, json.dumps(output_payload or {}, sort_keys=True), run_id))
    return True


def fail_agent_run(run_id, error, at_time=None):
    finished = at_time or utc_now()
    with db_session() as conn:
        row = conn.execute("SELECT started_at FROM agent_runs WHERE run_id=?", (run_id,)).fetchone()
        if row:
            from datetime import datetime
            start, end = datetime.fromisoformat(row["started_at"]), datetime.fromisoformat(finished)
            duration = max(0, (end - start).total_seconds() * 1000)
            conn.execute("UPDATE agent_runs SET status='FAILED',finished_at=?,duration_ms=?,error=? WHERE run_id=?",
                         (finished, duration, str(error)[:2000], run_id))


def list_agent_runs(limit=100):
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM agent_runs ORDER BY started_at DESC LIMIT ?", (max(1, min(int(limit), 500)),)).fetchall()
    return [{**dict(x), "input": json.loads(x["input_json"]), "output": json.loads(x["output_json"])} for x in rows]
