"""Explicit opportunity-journal capture and read-only event history."""
from fastapi import APIRouter, HTTPException, Query

from ..services.opportunity_journal import (
    capture_opportunity_snapshot,
    list_opportunity_events,
    opportunity_journal_status,
)

router = APIRouter(prefix="/api/live-market/opportunity-journal", tags=["Opportunity journal"])


@router.post("/capture")
def capture():
    """Capture a current 1m research snapshot; never submits or changes an order."""
    try:
        return capture_opportunity_snapshot("1m")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/events")
def events(
    limit: int = Query(default=50, ge=1, le=250),
    symbol: str | None = Query(default=None, min_length=6, max_length=12),
):
    try:
        return list_opportunity_events(limit=limit, symbol=symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/status")
def status():
    return opportunity_journal_status()
