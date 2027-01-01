"""Live data research controls, live-paper readiness and read-only intelligence."""
from typing import Literal
import hashlib
import json

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..services.live_tick_recorder import live_tick_recorder
from ..services.live_tick_bars import live_tick_bar_service
from ..services.live_intelligence import live_intelligence_service
from ..services.live_feed_health import live_feed_health_service
from ..services.live_microstructure import live_microstructure_service
from ..services.live_paper import (
    create_live_paper_order as create_legacy_live_paper_order,
    close_live_paper_position as close_legacy_live_paper_position,
    live_paper_state as legacy_live_paper_state,
)
from ..services.unified_paper import (
    submit_paper_order, fill_paper_order, paper_engine_state,
)
from ..services.event_store import utc_now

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


def _live_position_view(item: dict, fills: list[dict]) -> dict:
    position_id = item["position_id"]
    exits = [fill for fill in fills if fill["position_id"] == position_id and fill["fill_type"] == "EXIT"]
    exit_quantity = sum(float(fill["quantity_units"]) for fill in exits)
    exit_notional = sum(float(fill["quantity_units"]) * float(fill["fill_price"]) for fill in exits)
    average_exit = exit_notional / exit_quantity if exit_quantity else None
    gross = float(item.get("realized_gross_pnl") or 0)
    commissions = float(item.get("entry_commission") or 0) + float(item.get("exit_commission") or 0)
    return {
        **item,
        "entry_price": item.get("average_entry_price"),
        "exit_price": average_exit,
        "gross_pnl": gross if item.get("status") in {"CLOSED", "PARTIALLY_CLOSED"} else None,
        "net_pnl": gross - commissions if item.get("status") in {"CLOSED", "PARTIALLY_CLOSED"} else None,
    }


def _live_fill_view(item: dict) -> dict:
    try:
        payload = json.loads(item.get("payload_json") or "{}")
    except (TypeError, ValueError):
        payload = {}
    return {
        **item,
        "created_at": item.get("recorded_at"),
        "quote_event_time": item.get("event_time"),
        "quote_age_seconds": payload.get("quote_age_seconds", 0),
        "gross_pnl": None,
        "net_pnl": None,
    }


@router.post("/paper/orders")
def create_paper_order(request: PaperOrderRequest):
    """Create/fill Live-Paper through the same ledger used by Historical-Paper."""
    try:
        snapshot = paper_engine_state(500)
        order = next((item for item in snapshot["orders"]
                      if item["idempotency_key"] == request.idempotency_key), None)
        if order is None:
            order_result = submit_paper_order(
                mode="LIVE_PAPER", symbol=request.symbol, side=request.side,
                quantity_units=request.quantity_units, idempotency_key=request.idempotency_key,
                decision_time=utc_now(), commission_bps_per_side=request.commission_bps_per_side,
                slippage_bps_per_side=request.slippage_bps, source_name=None,
            )
            order = order_result["order"]
        if order["status"] == "REJECTED":
            raise HTTPException(status_code=409, detail=order.get("rejection_reason") or "Live-Paper order rejected.")
        if order["status"] in {"ACCEPTED", "PARTIALLY_FILLED"}:
            fill_key = "live-fill-" + hashlib.sha256((request.idempotency_key + ":fill").encode()).hexdigest()[:48]
            remaining = float(order["requested_quantity"]) - float(order["filled_quantity"])
            result = fill_paper_order(
                order_id=order["order_id"], quantity_units=remaining,
                idempotency_key=fill_key,
            )
            order, fill, position = result["order"], result["fill"], result["position"]
        else:
            snapshot = paper_engine_state(500)
            fill = next((item for item in snapshot["fills"] if item["order_id"] == order["order_id"]), None)
            position = next((item for item in snapshot["positions"] if item["position_id"] == order.get("position_id")), None)
        if not position:
            raise HTTPException(status_code=409, detail="Order accepted but a completed position snapshot is not available.")
        return {
            "order": order, "fill": _live_fill_view(fill) if fill else None,
            "position": _live_position_view(position, [fill] if fill else []),
            "simulated": True, "simulated_only": True, "live_trading_enabled": False,
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.post("/paper/positions/{position_id}/close")
def close_paper_position(position_id: str, request: PaperCloseRequest):
    try:
        snapshot = paper_engine_state(500)
        position = next((item for item in snapshot["positions"]
                         if item["position_id"] == position_id and item["mode"] == "LIVE_PAPER"), None)
        if position:
            side = "SHORT" if position["side"] == "LONG" else "LONG"
            order_key = "live-exit-" + hashlib.sha256(request.idempotency_key.encode()).hexdigest()[:48]
            order = next((item for item in snapshot["orders"] if item["idempotency_key"] == order_key), None)
            if position["status"] == "CLOSED":
                if not order or order["status"] != "FILLED":
                    raise HTTPException(status_code=409, detail="Paper position is already closed.")
                existing_fill = next((item for item in snapshot["fills"] if item["order_id"] == order["order_id"]), None)
                if not existing_fill:
                    raise HTTPException(status_code=409, detail="Closed order has no recorded fill.")
                return {
                    "order": order, "fill": _live_fill_view(existing_fill),
                    "position": _live_position_view(position, snapshot["fills"]),
                    "simulated": True, "simulated_only": True, "live_trading_enabled": False,
                }
            if order is None:
                order_result = submit_paper_order(
                    mode="LIVE_PAPER", symbol=position["symbol"], side=side,
                    quantity_units=position["open_quantity_units"], idempotency_key=order_key,
                    decision_time=utc_now(), strategy_id=position.get("strategy_id"),
                    purpose="EXIT", position_id=position_id,
                    commission_bps_per_side=request.commission_bps_per_side,
                    slippage_bps_per_side=request.slippage_bps, source_name=position.get("source_name"),
                    portfolio_key=position.get("portfolio_key") or "default",
                )
                order = order_result["order"]
            if order["status"] == "REJECTED":
                raise HTTPException(status_code=409, detail=order.get("rejection_reason") or "Paper close rejected.")
            fill_key = "live-exit-fill-" + hashlib.sha256(request.idempotency_key.encode()).hexdigest()[:44]
            if order["status"] in {"ACCEPTED", "PARTIALLY_FILLED"}:
                remaining = float(order["requested_quantity"]) - float(order["filled_quantity"])
                result = fill_paper_order(
                    order_id=order["order_id"], quantity_units=remaining,
                    idempotency_key=fill_key,
                )
            else:
                current = paper_engine_state(500)
                existing_fill = next((item for item in current["fills"] if item["order_id"] == order["order_id"]), None)
                current_position = next((item for item in current["positions"] if item["position_id"] == position_id), None)
                if not existing_fill or not current_position:
                    raise HTTPException(status_code=409, detail="Existing close order has no completed fill snapshot.")
                result = {"order": order, "fill": existing_fill, "position": current_position}
            return {
                "order": result["order"], "fill": _live_fill_view(result["fill"]),
                "position": _live_position_view(result["position"], [result["fill"]]),
                "simulated": True, "simulated_only": True, "live_trading_enabled": False,
            }

        # Positions created before Build 5.4 remain closeable in the legacy ledger.
        return close_legacy_live_paper_position(position_id=position_id, **request.model_dump())
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/paper/state")
def get_paper_state(limit: int = Query(default=100, ge=1, le=500)):
    legacy = legacy_live_paper_state(limit)
    unified = paper_engine_state(limit)
    live_positions = [item for item in unified["positions"] if item["mode"] == "LIVE_PAPER"]
    live_orders = [item for item in unified["orders"] if item["mode"] == "LIVE_PAPER"]
    live_fills = [item for item in unified["fills"] if item["mode"] == "LIVE_PAPER"]
    live_fill_views = [_live_fill_view(item) for item in live_fills]
    positions = [_live_position_view(item, live_fills) for item in live_positions]
    positions.extend(legacy.get("positions", []))
    orders = live_orders + legacy.get("orders", [])
    fills = live_fill_views + legacy.get("fills", [])
    positions.sort(key=lambda item: item.get("opened_at") or "", reverse=True)
    orders.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    fills.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return {
        "positions": positions[:limit], "orders": orders[:limit], "fills": fills[:limit],
        "simulated_only": True, "live_trading_enabled": False,
        "ledger": "BUILD_5_4_UNIFIED_PLUS_READ_ONLY_LEGACY_HISTORY",
    }


@router.get("/intelligence/snapshot")
def intelligence_snapshot(timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"] = "1m"):
    """Return read-only per-pair features, regime heuristics and candidates."""
    try:
        return live_intelligence_service.snapshot(timeframe)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
