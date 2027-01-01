"""Read-only quote reliability inspection and append-only audit history."""
from fastapi import APIRouter, HTTPException, Query

from ..services.paper_risk_reliability import (
    inspect_quote_reliability, list_quote_reliability_audits,
    record_quote_reliability_audit,
)

router = APIRouter(prefix="/api/risk/reliability", tags=["Paper risk reliability"])


@router.get("")
def quote_reliability(max_age_seconds: float | None = Query(default=None, gt=0, le=3600)):
    try:
        return inspect_quote_reliability(max_age_seconds=max_age_seconds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/audit")
def audit_quote_reliability(max_age_seconds: float | None = Query(default=None, gt=0, le=3600)):
    try:
        return record_quote_reliability_audit(max_age_seconds=max_age_seconds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:500]) from exc


@router.get("/history")
def quote_reliability_history(limit: int = Query(default=20, ge=1, le=100)):
    return {"items": list_quote_reliability_audits(limit)}
