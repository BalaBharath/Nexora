"""Explicit user-triggered protective checks for live-paper positions."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services.paper_protection import list_protections, set_protection, check_and_execute_protection

router = APIRouter(prefix="/api/risk/protection", tags=["Live-paper protection"])


class ProtectionSetRequest(BaseModel):
    position_id: str = Field(min_length=8, max_length=128)
    stop_loss_price: float | None = Field(default=None, gt=0)
    take_profit_price: float | None = Field(default=None, gt=0)


class ProtectionCheckRequest(BaseModel):
    position_id: str = Field(min_length=8, max_length=128)
    slippage_bps: float = Field(ge=0, le=1000)
    commission_bps_per_side: float = Field(ge=0, le=1000)


@router.get("")
def get_protection():
    return list_protections()


@router.post("/set")
def put_protection(request: ProtectionSetRequest):
    try:
        return set_protection(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/check")
def check_protection(request: ProtectionCheckRequest):
    try:
        return check_and_execute_protection(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc
