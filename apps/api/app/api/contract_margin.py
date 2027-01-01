"""Operator-supplied contract and margin calculator. No broker account access."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services.contract_margin import calculate_contract_margin

router = APIRouter(prefix="/api/risk/contract-margin", tags=["Contract and margin estimate"])


class ContractMarginRequest(BaseModel):
    symbol: str = Field(min_length=6, max_length=7)
    lots: float = Field(gt=0, le=1000)
    contract_size_units: float = Field(gt=0, le=100_000_000)
    minimum_lots: float = Field(gt=0, le=1000)
    lot_step: float = Field(ge=0.000001, le=1000)
    leverage: float = Field(ge=1, le=1000)
    reference_price: float = Field(gt=0, le=1_000_000)
    quote_to_usd_rate: float = Field(gt=0, le=1_000_000)
    account_equity_usd: float = Field(gt=0, le=1_000_000_000_000)
    existing_margin_used_usd: float = Field(default=0, ge=0, le=1_000_000_000_000)
    max_margin_usage_pct: float = Field(default=50, ge=1, le=100)


@router.post("/calculate")
def contract_margin(request: ContractMarginRequest):
    try:
        return calculate_contract_margin(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
