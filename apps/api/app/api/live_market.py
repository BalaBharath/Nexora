"""Read-only live quote connection endpoints. No order endpoints are exposed."""
from fastapi import APIRouter, HTTPException, Query

from ..services.live_market_data import live_market_service

router = APIRouter(prefix="/api/live-market", tags=["Live market data"])


@router.get("/status")
def status():
    return live_market_service.status()


@router.post("/connect")
def connect():
    try:
        return live_market_service.connect()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:1000]) from exc


@router.post("/snapshot")
def snapshot():
    try:
        return live_market_service.capture_snapshot()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:1000]) from exc


@router.post("/disconnect")
def disconnect():
    return live_market_service.disconnect()


@router.get("/snapshots")
def snapshots(
    symbol: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
):
    try:
        return {"items": live_market_service.history(symbol=symbol, limit=limit)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
