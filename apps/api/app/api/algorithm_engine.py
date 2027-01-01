"""Builds 5.2-5.3 algorithm contract and point-in-time quote replay APIs."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from ..services.unified_algorithm import evaluate_strategy, list_strategy_definitions
from ..services.algorithm_replay import (
    get_algorithm_replay, list_algorithm_replays, run_algorithm_replay,
)

router = APIRouter(prefix="/api/algorithm-engine", tags=["Algorithm engine"])


class CostModel(BaseModel):
    spread_bps: float = Field(default=0, ge=0, le=1000)
    commission_bps_per_side: float = Field(default=0, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=0, ge=0, le=1000)


class StrategyEvaluationRequest(BaseModel):
    strategy_id: Literal["ema_trend", "rsi_reversion"]
    symbol: str
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"]
    decision_time: str
    bars: list[dict] = Field(min_length=1, max_length=2000)
    parameters: dict = Field(default_factory=dict)
    cost_model: CostModel = Field(default_factory=CostModel)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.upper().replace("/", "").strip()


class ReplayRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=7)
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"]
    start_date: date
    end_date: date
    provider_id: str = Field(default="dukascopy_s3", min_length=1, max_length=80)
    strategy_ids: list[Literal["ema_trend", "rsi_reversion"]] = Field(
        default_factory=lambda: ["ema_trend", "rsi_reversion"], min_length=1, max_length=2
    )
    availability_policy: Literal[
        "PUBLIC_INFORMATION_REPLAY", "NEXORA_OBSERVED_REPLAY", "SOURCE_TIMESTAMP_RECONSTRUCTION"
    ] = "SOURCE_TIMESTAMP_RECONSTRUCTION"
    source_delay_seconds: float = Field(default=0, ge=0, le=3600)
    commission_bps_per_side: float = Field(default=2, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=0.5, ge=0, le=1000)
    quantity_units: float = Field(default=10000, gt=0, le=1_000_000_000)
    max_decisions: int = Field(default=2000, ge=1, le=10000)

    @field_validator("symbols")
    @classmethod
    def normalize_symbols(cls, values: list[str]) -> list[str]:
        cleaned = [str(value).upper().replace("/", "").strip() for value in values]
        if any(not value for value in cleaned) or len(set(cleaned)) != len(cleaned):
            raise ValueError("symbols must be non-empty and unique")
        return cleaned

    @field_validator("strategy_ids")
    @classmethod
    def unique_strategies(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("strategy_ids must be unique")
        return values


@router.get("/strategies")
def strategies():
    return list_strategy_definitions()


@router.post("/evaluate")
def evaluate(request: StrategyEvaluationRequest):
    try:
        return evaluate_strategy(
            strategy_id=request.strategy_id, symbol=request.symbol, timeframe=request.timeframe,
            bars=request.bars, decision_time=request.decision_time,
            parameters=request.parameters, cost_model=request.cost_model.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/replay")
def replay(request: ReplayRequest):
    try:
        return run_algorithm_replay(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/replays")
def replays(limit: int = Query(default=20, ge=1, le=100)):
    return {"items": list_algorithm_replays(limit)}


@router.get("/replays/{run_id}")
def replay_detail(run_id: str):
    item = get_algorithm_replay(run_id)
    if not item:
        raise HTTPException(status_code=404, detail="Algorithm replay not found")
    return item
