"""Cost sensitivity and chronological walk-forward research endpoints."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from ..services.tick_cost_sensitivity import run_tick_cost_sensitivity
from ..services.walk_forward import list_walk_forward_runs, run_walk_forward_validation

router = APIRouter(prefix="/api/research-validation", tags=["Research validation"])


class ValidationRequest(BaseModel):
    symbol: str
    timeframe: Literal["1m", "5m", "15m", "1h", "4h", "1d"]
    strategy_id: Literal["ema_trend", "rsi_reversion"] = "ema_trend"
    start_date: date
    end_date: date
    initial_equity: float = Field(default=10_000, gt=0, le=1_000_000_000_000)
    cost_bps_per_side: float = Field(default=0.0, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=0.5, ge=0, le=1000)
    position_fraction: float = Field(default=0.1, gt=0, le=0.5)
    provider_id: str = Field(default="dukascopy_s3", min_length=1, max_length=80)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.upper().replace("/", "").strip()


class WalkForwardRequest(ValidationRequest):
    folds: int = Field(default=5, ge=3, le=5)


@router.post("/cost-sensitivity")
def cost_sensitivity(request: ValidationRequest):
    try:
        return run_tick_cost_sensitivity(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/walk-forward")
def walk_forward(request: WalkForwardRequest):
    try:
        return run_walk_forward_validation(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/walk-forward")
def walk_forward_runs(limit: int = Query(default=20, ge=1, le=100)):
    return {"items": list_walk_forward_runs(limit)}
