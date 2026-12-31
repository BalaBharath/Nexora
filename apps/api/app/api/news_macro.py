from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from ..domain.news_macro_schemas import GdeltNewsSyncRequest, FredSeriesSyncRequest
from ..services.news_macro_connectors import (
    MAX_CALENDAR_CSV_BYTES, ProviderError, import_calendar_csv, intelligence_summary, provider_status,
    sync_fred_series, sync_gdelt_news,
)
from ..core.database import db_session
import json

router = APIRouter(prefix="/api")


@router.get("/intelligence/summary")
def summary():
    return intelligence_summary()


@router.get("/intelligence/providers")
def providers():
    return provider_status()


@router.post("/intelligence/news/gdelt/sync")
def gdelt_sync(request: GdeltNewsSyncRequest):
    try:
        return sync_gdelt_news(request.query, request.start_at, request.end_at, request.max_records)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except ProviderError as exc:
        raise HTTPException(502, str(exc))


@router.post("/intelligence/macro/fred/sync")
def fred_sync(request: FredSeriesSyncRequest):
    try:
        return sync_fred_series(request.series_id, request.observation_start, request.observation_end)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except ProviderError as exc:
        raise HTTPException(502, str(exc))


@router.post("/intelligence/calendar/import-csv")
async def calendar_import(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Upload a .csv file")
    content = await file.read(MAX_CALENDAR_CSV_BYTES + 1)
    if len(content) > MAX_CALENDAR_CSV_BYTES:
        raise HTTPException(413, "Calendar CSV upload is limited to 5 MB")
    try:
        return import_calendar_csv(content)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/intelligence/facts")
def recent_facts(limit: int = Query(30, ge=1, le=100)):
    with db_session() as conn:
        rows = conn.execute("""SELECT f.* FROM pit_facts f
            JOIN (SELECT fact_key,MAX(revision) revision FROM pit_facts GROUP BY fact_key) latest
            ON latest.fact_key=f.fact_key AND latest.revision=f.revision
            ORDER BY f.ingested_at DESC LIMIT ?""", (limit,)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json"))
        items.append(item)
    return {"items": items}
