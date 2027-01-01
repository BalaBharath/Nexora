"""Configuration and status for realized-P&L paper circuit breakers."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services.paper_circuit_breakers import (
    configure_paper_circuit_breakers, get_paper_circuit_breaker_snapshot,
)

router = APIRouter(prefix="/api/risk/circuit-breaker", tags=["Paper circuit breakers"])


class CircuitBreakerConfigureRequest(BaseModel):
    account_equity_usd: float = Field(gt=0, le=100_000_000)
    daily_loss_limit_percent: float = Field(ge=0.1, le=20)
    max_drawdown_percent: float = Field(ge=0.1, le=50)
    enabled: bool = True
    acknowledge_baseline_reset: bool = False


@router.get("")
def get_circuit_breaker():
    return get_paper_circuit_breaker_snapshot()


@router.post("/configure")
def configure_circuit_breaker(request: CircuitBreakerConfigureRequest):
    try:
        return configure_paper_circuit_breakers(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
