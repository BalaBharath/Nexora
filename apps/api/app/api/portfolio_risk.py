"""Read-only portfolio risk visibility and paper-entry preflight."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services.portfolio_risk import portfolio_risk_snapshot, evaluate_paper_entry
from ..services.paper_risk_sizing import calculate_live_paper_size

router = APIRouter(prefix="/api/risk", tags=["Portfolio risk"])


class PaperRiskPreflightRequest(BaseModel):
    symbol: str = Field(min_length=6, max_length=12)
    side: str
    quantity_units: float = Field(gt=0, le=1_000_000_000)


class PaperPositionSizeRequest(BaseModel):
    symbol: str = Field(min_length=6, max_length=12)
    side: str
    account_equity_usd: float = Field(gt=0, le=100_000_000)
    risk_percent: float = Field(ge=0.01, le=2.0)
    stop_loss_price: float = Field(gt=0)




@router.get("/portfolio")
def portfolio_risk():
    return portfolio_risk_snapshot()


@router.post("/paper-preflight")
def paper_preflight(request: PaperRiskPreflightRequest):
    try:
        return evaluate_paper_entry(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/size")
def paper_position_size(request: PaperPositionSizeRequest):
    try:
        return calculate_live_paper_size(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
