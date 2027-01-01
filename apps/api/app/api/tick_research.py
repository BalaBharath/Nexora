"""Read-only tick research endpoints and quote-side historical backtesting."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from ..services.tick_bars import get_tick_bar_coverage, read_tick_bars
from ..services.tick_research import list_tick_research_backtests, run_tick_bar_backtest

router = APIRouter(prefix="/api/tick-research", tags=["Tick research"])


class TickBarBacktestRequest(BaseModel):
    symbol: str
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"]
    strategy_id: Literal["ema_trend", "rsi_reversion"] = "ema_trend"
    start_date: date
    end_date: date
    initial_equity: float = Field(default=10_000, gt=0, le=1_000_000_000_000)
    cost_bps_per_side: float = Field(default=0.0, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=0.5, ge=0, le=1000)
    position_fraction: float = Field(default=0.1, gt=0, le=0.5)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.upper().replace("/", "").strip()


@router.get("/coverage")
def coverage(provider_id: str = "dukascopy_s3"):
    try:
        return get_tick_bar_coverage(provider_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/bars")
def bars(
    symbol: str,
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"],
    start_date: date,
    end_date: date,
    limit: int = Query(default=500, ge=1, le=10_000),
):
    try:
        rows = read_tick_bars(symbol, timeframe, start_date, end_date, limit=limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"symbol": symbol.upper().replace("/", ""), "timeframe": timeframe,
            "count": len(rows), "bars": rows, "timezone": "UTC"}


@router.post("/backtests")
def backtest(request: TickBarBacktestRequest):
    try:
        return run_tick_bar_backtest(
            request.symbol, request.timeframe, request.strategy_id,
            request.start_date, request.end_date, request.initial_equity,
            request.cost_bps_per_side, request.slippage_bps_per_side,
            request.position_fraction,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/backtests")
def backtests(limit: int = Query(default=20, ge=1, le=100)):
    return {"items": list_tick_research_backtests(limit)}
