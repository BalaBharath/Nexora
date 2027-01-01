"""Live data research controls, live-paper readiness and read-only intelligence."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..services.live_tick_recorder import live_tick_recorder
from ..services.live_tick_bars import live_tick_bar_service
from ..services.live_intelligence import live_intelligence_service
from ..services.live_feed_health import live_feed_health_service
from ..services.live_microstructure import live_microstructure_service
from ..services.live_paper import (
    create_live_paper_order,
    close_live_paper_position,
    live_paper_state,
)

router = APIRouter(prefix="/api/live-market", tags=["Live Forex research"])


class BarBuildRequest(BaseModel):
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"] = "1m"
    lookback_minutes: int = Field(default=60, ge=1, le=259200)


class PaperOrderRequest(BaseModel):
    symbol: str = Field(min_length=6, max_length=12)
    side: Literal["LONG", "SHORT"]
    quantity_units: float = Field(gt=0, le=1_000_000_000)
    slippage_bps: float = Field(ge=0, le=1000)
    commission_bps_per_side: float = Field(ge=0, le=1000)
    idempotency_key: str = Field(min_length=8, max_length=128)


class PaperCloseRequest(BaseModel):
    slippage_bps: float = Field(ge=0, le=1000)
    commission_bps_per_side: float = Field(ge=0, le=1000)
    idempotency_key: str = Field(min_length=8, max_length=128)


@router.get("/feed-health")
def feed_health():
    """Read-only per-pair freshness and recorder health for the active broker source."""
    return live_feed_health_service.snapshot()


@router.get("/microstructure")
def microstructure(window_seconds: int = Query(default=300, ge=30, le=900)):
    """Read-only quote-update velocity, midpoint movement and spread diagnostics."""
    return live_microstructure_service.snapshot(window_seconds)


@router.get("/recorder/status")
def recorder_status():
    return live_tick_recorder.status()


@router.post("/recorder/start")
def recorder_start():
    try:
        return live_tick_recorder.start()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:1000]) from exc


@router.post("/recorder/stop")
def recorder_stop():
    return live_tick_recorder.stop()


@router.post("/bars/build")
def build_live_bars(request: BarBuildRequest):
    try:
        return live_tick_bar_service.build_bars(request.timeframe, request.lookback_minutes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/bars")
def get_live_bars(
    symbol: str | None = None,
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"] = "1m",
    limit: int = Query(default=100, ge=1, le=1000),
):
    try:
        return {"items": live_tick_bar_service.list_bars(symbol, timeframe, limit)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/paper/readiness")
def paper_readiness(symbol: str = "EURUSD"):
    """Explain whether a new paper fill can use a fresh quote from active MT5."""
    try:
        return live_intelligence_service.paper_readiness(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/paper/orders")
def create_paper_order(request: PaperOrderRequest):
    try:
        return create_live_paper_order(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.post("/paper/positions/{position_id}/close")
def close_paper_position(position_id: str, request: PaperCloseRequest):
    try:
        return close_live_paper_position(position_id=position_id, **request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/paper/state")
def get_paper_state(limit: int = Query(default=100, ge=1, le=500)):
    return live_paper_state(limit)


@router.get("/intelligence/snapshot")
def intelligence_snapshot(timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"] = "1m"):
    """Return read-only per-pair features, regime heuristics and candidates."""
    try:
        return live_intelligence_service.snapshot(timeframe)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
