"""Research protocol and multi-timeframe decision diagnostics."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from ..services.research_protocol import (
    build_five_year_validation_plan,
    combine_timeframe_councils,
    provider_readiness_snapshot,
)
from ..services.strategy_council import build_council_snapshot

router = APIRouter(prefix="/api/research-protocol", tags=["Research protocol"])


@router.get("/five-year-plan")
def five_year_plan(start_date: date = Query(...), end_date: date = Query(...)):
    try:
        return build_five_year_validation_plan(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/provider-readiness")
def provider_readiness():
    return provider_readiness_snapshot()


class ConfluenceRequest(BaseModel):
    timeframes: list[Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"]] = Field(
        default_factory=lambda: ["5m", "15m", "1h", "4h"], min_length=2, max_length=5
    )
    maximum_spread_bps: float = Field(default=5.0, ge=0, le=1000)

    @field_validator("timeframes")
    @classmethod
    def unique_timeframes(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Choose each timeframe only once")
        return value


@router.post("/multi-timeframe-confluence")
def multi_timeframe_confluence(request: ConfluenceRequest):
    try:
        snapshots = [
            build_council_snapshot(timeframe, request.maximum_spread_bps)
            for timeframe in request.timeframes
        ]
        return combine_timeframe_councils(snapshots)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
