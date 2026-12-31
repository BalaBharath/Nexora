from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from ..domain.point_in_time_schemas import PointInTimeFactCreate, ReplayRequest
from ..services.point_in_time import (
    POLICIES, get_point_in_time_summary, import_bars_csv, import_tick_archive_range,
    list_facts_as_of, read_bars_as_of, record_fact,
)
from ..services.historical_replay import (
    get_replay_session, list_replay_sessions, list_replay_steps, run_historical_replay,
)

router = APIRouter(prefix="/api")


@router.get("/point-in-time/summary")
def point_in_time_summary():
    return get_point_in_time_summary()


@router.post("/point-in-time/facts")
def create_point_in_time_fact(request: PointInTimeFactCreate):
    try:
        return record_fact(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/point-in-time/facts")
def point_in_time_facts(as_of: str, policy: str = Query(...), limit: int = 200,
                        fact_type: str | None = None, scope: str | None = None):
    if policy not in POLICIES:
        raise HTTPException(400, f"Unsupported policy. Use: {', '.join(POLICIES)}")
    try:
        return {"items": list_facts_as_of(as_of, policy, limit=limit, fact_type=fact_type, scope=scope)}
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/point-in-time/bars/import-csv")
async def import_point_in_time_bars(symbol: str, timeframe: str = "1h",
                                    source_id: str = "manual_import", source_name: str = "manual_provider_export",
                                    file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Upload a .csv file")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "PIT CSV uploads are limited to 20 MB per request")
    try:
        return import_bars_csv(content, symbol, timeframe, source_id, source_name)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/point-in-time/bars/import-tick-archive")
def import_point_in_time_tick_archive(symbol: str, timeframe: str = "1m",
                                      start_date: str = Query(...), end_date: str = Query(...),
                                      provider_id: str = "dukascopy_s3",
                                      source_delay_seconds: float = Query(1.0, ge=0, le=3600)):
    try:
        return import_tick_archive_range(symbol, timeframe, start_date, end_date,
                                         provider_id, source_delay_seconds)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/point-in-time/bars")
def point_in_time_bars(symbol: str, timeframe: str = "1h", as_of: str = Query(...),
                       policy: str = Query(...), source_name: str | None = None, limit: int = 500):
    if policy not in POLICIES:
        raise HTTPException(400, f"Unsupported policy. Use: {', '.join(POLICIES)}")
    try:
        return {"symbol": symbol.upper().replace("/", ""), "timeframe": timeframe,
                "as_of": as_of, "policy": policy,
                "bars": read_bars_as_of(symbol, timeframe, as_of, policy, source_name, limit)}
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/replay/run")
def replay_run(request: ReplayRequest):
    try:
        data = request.model_dump()
        data["symbols"] = [str(x).upper().replace("/", "").strip() for x in data["symbols"]]
        return run_historical_replay(**data)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/replay/sessions")
def replay_sessions(limit: int = 30):
    return {"items": list_replay_sessions(limit)}


@router.get("/replay/sessions/{session_id}")
def replay_session(session_id: str):
    item = get_replay_session(session_id)
    if not item:
        raise HTTPException(404, "Replay session not found")
    return item


@router.get("/replay/sessions/{session_id}/steps")
def replay_session_steps(session_id: str, limit: int = 500):
    if not get_replay_session(session_id):
        raise HTTPException(404, "Replay session not found")
    return {"items": list_replay_steps(session_id, limit)}
