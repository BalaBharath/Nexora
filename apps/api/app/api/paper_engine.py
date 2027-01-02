"""Build 5.4 shared simulated paper order and position lifecycle API."""
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from ..services.unified_paper import (
    submit_paper_order, fill_paper_order, cancel_paper_order,
    protect_paper_position, close_paper_position, paper_engine_state,
)
from ..services.paper_engine_reconciliation import (
    run_paper_engine_reconciliation,
    list_paper_engine_reconciliation_runs,
    get_paper_engine_reconciliation_run,
)
from ..services.paper_mode_risk import paper_mode_risk_snapshot
router = APIRouter(prefix="/api/paper-engine", tags=["Unified paper execution"])
class OrderRequest(BaseModel):
    mode: Literal["LIVE_PAPER", "HISTORICAL_PAPER"]
    symbol: str
    side: Literal["LONG", "SHORT"]
    quantity_units: float = Field(gt=0, le=1_000_000_000)
    idempotency_key: str = Field(min_length=8, max_length=128)
    decision_time: str
    strategy_id: str | None = None
    decision_id: str | None = None
    commission_bps_per_side: float = Field(default=2, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=0.5, ge=0, le=1000)
    stop_loss_price: float | None = Field(default=None, gt=0)
    take_profit_price: float | None = Field(default=None, gt=0)
    source_name: str | None = None
    portfolio_key: str = Field(default="default", min_length=1, max_length=128)
class FillRequest(BaseModel):
    quantity_units: float = Field(gt=0)
    idempotency_key: str = Field(min_length=8, max_length=128)
    quote: dict | None = None
class CancelRequest(BaseModel):
    reason: str = Field(default="USER_CANCELLED", max_length=500)
class ProtectRequest(BaseModel):
    stop_loss_price: float | None = Field(default=None, gt=0)
    take_profit_price: float | None = Field(default=None, gt=0)
class CloseRequest(BaseModel):
    quantity_units: float | None = Field(default=None, gt=0)
    idempotency_key: str = Field(min_length=8, max_length=128)
    quote: dict | None = None
@router.get("/state")
def state(limit: int = 100):
    return paper_engine_state(limit)
@router.post("/orders")
def create_order(request: OrderRequest):
    try:
        return submit_paper_order(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
@router.post("/orders/{order_id}/fills")
def fill_order(order_id: str, request: FillRequest):
    try:
        return fill_paper_order(order_id=order_id, **request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, request: CancelRequest):
    try:
        return cancel_paper_order(order_id=order_id, **request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
@router.post("/positions/{position_id}/protect")
def protect_position(position_id: str, request: ProtectRequest):
    try:
        return protect_paper_position(position_id=position_id, **request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
@router.post("/positions/{position_id}/close")
def close_position(position_id: str, request: CloseRequest):
    try:
        return close_paper_position(position_id=position_id, **request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@router.post("/reconciliation/run")
def run_reconciliation():
    try:
        return run_paper_engine_reconciliation()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/reconciliation/runs")
def reconciliation_runs(limit: int = 50):
    try:
        return list_paper_engine_reconciliation_runs(limit=limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/reconciliation/runs/{run_id}")
def reconciliation_run(run_id: str):
    result = get_paper_engine_reconciliation_run(run_id)
    if result is None:
        raise HTTPException(404, "Reconciliation run not found.")
    return result

@router.get("/risk")
def paper_mode_risk(mode: Literal["LIVE_PAPER", "HISTORICAL_PAPER"] = "LIVE_PAPER",
                    portfolio_key: str = "default"):
    try:
        return paper_mode_risk_snapshot(mode=mode, portfolio_key=portfolio_key)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

