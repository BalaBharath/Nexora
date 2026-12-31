"""Read-only portfolio risk visibility and paper-entry preflight."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services.portfolio_risk import portfolio_risk_snapshot, evaluate_paper_entry

router = APIRouter(prefix="/api/risk", tags=["Portfolio risk"])


class PaperRiskPreflightRequest(BaseModel):
    symbol: str = Field(min_length=6, max_length=12)
    side: str
    quantity_units: float = Field(gt=0, le=1_000_000_000)


@router.get("/portfolio")
def portfolio_risk():
    return portfolio_risk_snapshot()


@router.post("/paper-preflight")
def paper_preflight(request: PaperRiskPreflightRequest):
    try:
        return evaluate_paper_entry(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
