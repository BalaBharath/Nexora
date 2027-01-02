"""Local historical archive operations; endpoints do not download provider data."""
from datetime import date

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..services.data_operations import (
    get_data_operations_summary, import_tick_archive_batch_to_pit, plan_tick_download,
)
from ..services.data_quality import audit_historical_tick_archive
from ..services.archive_readiness import build_archive_readiness_plan

router = APIRouter(prefix="/api/data-ops", tags=["Data operations"])


class PitArchiveBatchRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=7)
    timeframe: str = Field(default="5m", pattern=r"^(1m|5m|15m|30m|1h|4h|1d)$")
    start_date: date
    end_date: date
    provider_id: str = Field(default="dukascopy_s3", min_length=1, max_length=80)
    source_delay_seconds: float = Field(default=1.0, ge=0, le=3600)


@router.get("/summary")
def data_operations_summary(provider_id: str = "dukascopy_s3"):
    try:
        return get_data_operations_summary(provider_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/plan")
def historical_download_plan(
    start_date: date,
    end_date: date,
    symbols: str = Query(default="EURUSD", description="Comma-separated active Forex pairs"),
    provider_id: str = "dukascopy_s3",
):
    try:
        selected = [item.strip() for item in symbols.split(",") if item.strip()]
        return plan_tick_download(selected, start_date, end_date, provider_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/import-pit-bars")
def import_local_tick_bars_to_pit(request: PitArchiveBatchRequest):
    try:
        return import_tick_archive_batch_to_pit(
            symbols=request.symbols, timeframe=request.timeframe,
            start_date=request.start_date, end_date=request.end_date,
            provider_id=request.provider_id,
            source_delay_seconds=request.source_delay_seconds,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc

@router.get("/quality")
def historical_archive_quality(
    start_date: date,
    end_date: date,
    symbols: str = Query(default="EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,USDCHF,NZDUSD"),
    timeframes: str = Query(default="1m,5m,15m,30m,1h,4h,1d"),
    provider_id: str = "dukascopy_s3",
    verify_checksums: bool = True,
):
    try:
        selected_symbols = [item.strip() for item in symbols.split(",") if item.strip()]
        selected_timeframes = [item.strip() for item in timeframes.split(",") if item.strip()]
        return audit_historical_tick_archive(
            symbols=selected_symbols, start_date=start_date, end_date=end_date,
            timeframes=selected_timeframes, provider_id=provider_id,
            verify_checksums=verify_checksums,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc

@router.get("/readiness-plan")
def historical_archive_readiness_plan(
    start_date: date,
    end_date: date,
    symbols: str = Query(default="EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,USDCHF,NZDUSD"),
    timeframes: str = Query(default="1m,5m,15m,30m,1h,4h,1d"),
    provider_id: str = "dukascopy_s3",
):
    """Return a zero-network full-range acquisition and storage plan."""
    try:
        selected_symbols = [item.strip() for item in symbols.split(",") if item.strip()]
        selected_timeframes = [item.strip() for item in timeframes.split(",") if item.strip()]
        return build_archive_readiness_plan(
            symbols=selected_symbols, timeframes=selected_timeframes,
            start_date=start_date, end_date=end_date, provider_id=provider_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
