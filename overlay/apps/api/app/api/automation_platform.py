"""Combined strategy council, paper automation, replay and readiness APIs."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..services.automation_store import (
    get_control, list_automation_events, list_paper_attempts, latest_forward_assessment,
    update_control,
)
from ..services.historical_trade_replay import (
    historical_replay_detail, historical_replay_list, run_historical_trade_replay,
    inspect_local_historical_coverage,
)
from ..services.paper_automation import paper_automation_worker
from ..services.paper_forward_validation import assess_paper_forward
from ..services.paper_recovery import reconcile_paper_automation
from ..services.strategy_council import build_council_snapshot
from ..services.paper_circuit_breakers import get_paper_circuit_breaker_snapshot
from ..services.paper_protection_monitor import paper_protection_monitor

router = APIRouter(prefix="/api/automation", tags=["Nexora automation platform"])


class AutomationControlRequest(BaseModel):
    enabled: bool | None = None
    minimum_rule_strength: float | None = Field(default=None, ge=0.10, le=0.99)
    maximum_spread_bps: float | None = Field(default=None, ge=0.1, le=30.0)
    risk_percent: float | None = Field(default=None, ge=0.01, le=0.50)
    maximum_open_positions: int | None = Field(default=None, ge=1, le=5)
    maximum_trades_per_utc_day: int | None = Field(default=None, ge=1, le=20)
    maximum_quantity_units: int | None = Field(default=None, ge=1, le=1_000_000)
    stop_atr_multiple: float | None = Field(default=None, ge=0.5, le=5.0)
    target_r_multiple: float | None = Field(default=None, ge=0.5, le=10.0)
    poll_interval_seconds: int | None = Field(default=None, ge=3, le=60)
    protection_poll_interval_seconds: int | None = Field(default=None, ge=1, le=60)
    slippage_bps: float | None = Field(default=None, ge=0, le=100)
    commission_bps_per_side: float | None = Field(default=None, ge=0, le=100)


class HistoricalReplayRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=7)
    timeframe: str = "1h"
    start_date: str
    end_date: str
    strategy_id: Literal["ema_trend", "rsi_reversion"] = "ema_trend"
    initial_capital: float = Field(default=10000.0, gt=0, le=100_000_000)
    position_fraction: float = Field(default=0.10, ge=0.01, le=0.50)
    cost_bps_per_side: float = Field(default=2.0, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=1.0, ge=0, le=1000)
    stop_loss_pct: float = Field(default=1.0, ge=0.01, le=20.0)
    take_profit_pct: float | None = Field(default=2.0, ge=0.01, le=100.0)


class ForwardAssessmentRequest(BaseModel):
    minimum_trades: int = Field(default=30, ge=1, le=10000)
    minimum_active_days: int = Field(default=10, ge=1, le=3650)
    provider_id: str | None = None
    broker_label: str | None = None


@router.get("/status")
def status():
    controls = get_control()
    circuit = get_paper_circuit_breaker_snapshot()
    return {
        "controls": controls,
        "worker": paper_automation_worker.status(),
        "risk_circuit_breaker": {
            "configured": circuit.get("configured", False),
            "enabled": bool((circuit.get("policy") or {}).get("enabled")),
            "status": (circuit.get("status") or {}).get("status", "NOT_CONFIGURED"),
            "reasons": (circuit.get("status") or {}).get("reasons", []),
            "policy": circuit.get("policy"),
        },
        "protection_monitor": paper_protection_monitor.status(),
        "live_trading_enabled": False,
    }


@router.get("/control")
def control():
    return get_control()


@router.post("/control")
def save_control(request: AutomationControlRequest):
    try:
        patch = request.model_dump(exclude_unset=True)
        updated = update_control(patch)
        # Disabling the policy also signals the running worker immediately.
        # Enabling the policy never starts a worker; arming remains a separate action.
        if patch.get("enabled") is False:
            paper_automation_worker.stop(disable=False, acknowledge_pause=False)
        return {**updated, "live_trading_enabled": False}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/council/snapshot")
def council_snapshot(timeframe: Literal["1m", "5m", "15m", "1h"] = "1m",
                     maximum_spread_bps: float = Query(default=5.0, ge=0.1, le=30.0)):
    try:
        return build_council_snapshot(timeframe, maximum_spread_bps)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/events")
def events(limit: int = Query(default=100, ge=1, le=500)):
    return list_automation_events(limit)


@router.get("/attempts")
def attempts(limit: int = Query(default=100, ge=1, le=500)):
    return {"items": list_paper_attempts(limit), "simulated_only": True}


@router.get("/worker")
def worker_status():
    return paper_automation_worker.status()


@router.post("/worker/start")
def worker_start():
    try:
        return paper_automation_worker.start()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.post("/worker/stop")
def worker_stop():
    return paper_automation_worker.stop(disable=True, acknowledge_pause=True)


@router.get("/recovery/check")
def recovery_check():
    try:
        return reconcile_paper_automation()
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.post("/recovery/reconcile")
def recovery_reconcile():
    return recovery_check()


@router.post("/historical-replays")
def create_historical_replay(request: HistoricalReplayRequest):
    try:
        return run_historical_trade_replay(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/historical-coverage")
def historical_coverage(
    symbols: str = Query(min_length=6, max_length=90),
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"] = "1h",
    start_date: str = Query(min_length=10, max_length=40),
    end_date: str = Query(min_length=10, max_length=40),
):
    try:
        return inspect_local_historical_coverage(
            symbols=[item.strip() for item in symbols.split(",") if item.strip()],
            timeframe=timeframe, start_date=start_date, end_date=end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/historical-replays")
def historical_replays(limit: int = Query(default=20, ge=1, le=100)):
    return historical_replay_list(limit)


@router.get("/historical-replays/{replay_id}")
def historical_replay(replay_id: str):
    result = historical_replay_detail(replay_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Historical replay not found")
    return result


@router.post("/forward-assessment")
def forward_assessment(request: ForwardAssessmentRequest):
    try:
        return assess_paper_forward(**request.model_dump(), persist=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)[:1000]) from exc


@router.get("/forward-assessment/latest")
def forward_assessment_latest():
    return latest_forward_assessment() or {"report": None, "status": "NO_ASSESSMENT_YET"}
