"""Batch protection checks and explicitly armed paper protection monitor."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services.paper_protection_monitor import (
    check_all_protections, paper_protection_monitor,
)

router = APIRouter(prefix="/api/risk/protection", tags=["Paper protection monitor"])


class ProtectionSweepRequest(BaseModel):
    slippage_bps: float = Field(ge=0, le=1000)
    commission_bps_per_side: float = Field(ge=0, le=1000)


class ProtectionMonitorStartRequest(ProtectionSweepRequest):
    interval_seconds: int = Field(default=5, ge=1, le=60)


@router.post("/check-all")
def check_all(request: ProtectionSweepRequest):
    try:
        return check_all_protections(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/monitor")
def monitor_status():
    return paper_protection_monitor.status()


@router.post("/monitor/start")
def monitor_start(request: ProtectionMonitorStartRequest):
    try:
        return paper_protection_monitor.start(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.post("/monitor/stop")
def monitor_stop():
    return paper_protection_monitor.stop()
