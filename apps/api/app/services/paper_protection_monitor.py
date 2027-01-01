"""Explicitly armed, paper-only protective-level sweep and monitor.

The monitor is process-local, never auto-starts, and uses existing fresh-quote
paper-close logic. It is stopped on MT5 disconnect and API shutdown.
"""
from __future__ import annotations

import math
import threading
from datetime import datetime, timezone
from typing import Any

from .live_paper import _current_source
from .paper_protection import check_and_execute_protection, list_protections

_SWEEP_LOCK = threading.Lock()


def _validate_cost(name: str, value: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number between 0 and 1000") from exc
    if not math.isfinite(parsed) or not 0 <= parsed <= 1000:
        raise ValueError(f"{name} must be a finite number between 0 and 1000")
    return parsed


def check_all_protections(*, slippage_bps: float,
                          commission_bps_per_side: float) -> dict[str, Any]:
    """Check every ACTIVE protection once; close only triggered paper positions."""
    slip = _validate_cost("slippage_bps", slippage_bps)
    commission = _validate_cost("commission_bps_per_side", commission_bps_per_side)
    with _SWEEP_LOCK:
        protections = list_protections().get("items", [])
        active = [item for item in protections if item.get("protection_status") == "ACTIVE"]
        results: list[dict[str, Any]] = []
        for item in active:
            position_id = str(item["position_id"])
            try:
                result = check_and_execute_protection(
                    position_id=position_id,
                    slippage_bps=slip,
                    commission_bps_per_side=commission,
                )
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "status": "TRIGGERED" if result.get("triggered") else "CHECKED",
                    "result": result,
                })
            except Exception as exc:
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "status": "ERROR",
                    "error": str(exc)[:500],
                })
        triggered = sum(row["status"] == "TRIGGERED" for row in results)
        errors = sum(row["status"] == "ERROR" for row in results)
        return {
            "status": "PARTIAL" if errors else "COMPLETE",
            "protected_position_count": len(active),
            "checked_count": len(results) - errors,
            "triggered_count": triggered,
            "error_count": errors,
            "results": results,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "simulated_only": True,
            "live_trading_enabled": False,
        }


class PaperProtectionMonitor:
    """Single process-local worker, started and stopped only by explicit API calls."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._stop_event: threading.Event | None = None
        self._thread: threading.Thread | None = None
        self._interval_seconds = 5
        self._slippage_bps = 0.0
        self._commission_bps_per_side = 0.0
        self._started_at: str | None = None
        self._last_run_at: str | None = None
        self._run_count = 0
        self._checked_count = 0
        self._triggered_count = 0
        self._error_count = 0
        self._last_error: str | None = None
        self._state = "STOPPED"

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = bool(self._thread and self._thread.is_alive() and self._state == "RUNNING")
            return {
                "state": "RUNNING" if running else self._state,
                "running": running,
                "interval_seconds": self._interval_seconds,
                "slippage_bps": self._slippage_bps,
                "commission_bps_per_side": self._commission_bps_per_side,
                "started_at": self._started_at,
                "last_run_at": self._last_run_at,
                "run_count": self._run_count,
                "checked_count": self._checked_count,
                "triggered_count": self._triggered_count,
                "error_count": self._error_count,
                "last_error": self._last_error,
                "monitor_scope": "LIVE_PAPER_ONLY",
                "auto_start": False,
                "live_trading_enabled": False,
            }

    def start(self, *, interval_seconds: int = 5, slippage_bps: float,
              commission_bps_per_side: float) -> dict[str, Any]:
        try:
            interval = int(interval_seconds)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("interval_seconds must be a whole number between 1 and 60") from exc
        if not 1 <= interval <= 60:
            raise ValueError("interval_seconds must be between 1 and 60")
        slip = _validate_cost("slippage_bps", slippage_bps)
        commission = _validate_cost("commission_bps_per_side", commission_bps_per_side)
        source = _current_source()
        if source is None:
            raise ValueError("Connect MT5 before starting the protective paper monitor")
        active = [item for item in list_protections().get("items", [])
                  if item.get("protection_status") == "ACTIVE"
                  and str(item.get("broker_label") or "") == source[1]]
        if not active:
            raise ValueError("At least one open position with ACTIVE protection from the connected broker is required")
        with self._lock:
            if self._thread and self._thread.is_alive():
                return self.status()
            self._interval_seconds = interval
            self._slippage_bps = slip
            self._commission_bps_per_side = commission
            self._started_at = datetime.now(timezone.utc).isoformat()
            self._last_run_at = None
            self._run_count = 0
            self._checked_count = 0
            self._triggered_count = 0
            self._error_count = 0
            self._last_error = None
            self._stop_event = threading.Event()
            self._state = "RUNNING"
            self._thread = threading.Thread(
                target=self._run, args=(self._stop_event,),
                name="nexora-paper-protection-monitor", daemon=True,
            )
            self._thread.start()
        return self.status()

    def _run(self, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            try:
                if _current_source() is None:
                    raise RuntimeError("MT5 disconnected; protective monitor stopped")
                result = check_all_protections(
                    slippage_bps=self._slippage_bps,
                    commission_bps_per_side=self._commission_bps_per_side,
                )
                with self._lock:
                    self._run_count += 1
                    self._checked_count += int(result["checked_count"])
                    self._triggered_count += int(result["triggered_count"])
                    self._error_count += int(result["error_count"])
                    self._last_run_at = result["checked_at"]
                    errors = [x.get("error") for x in result["results"] if x.get("error")]
                    self._last_error = "; ".join(errors)[:1000] if errors else None
                if int(result.get("error_count", 0)) > 0:
                    with self._lock:
                        self._state = "PAUSED_ERROR"
                    break
                if int(result.get("protected_position_count", 0)) == 0:
                    # Nothing remains armed; release the worker instead of polling an empty ledger.
                    break
            except Exception as exc:
                with self._lock:
                    self._run_count += 1
                    self._error_count += 1
                    self._last_run_at = datetime.now(timezone.utc).isoformat()
                    self._last_error = str(exc)[:1000]
                with self._lock:
                    self._state = "PAUSED_ERROR"
                break
            if stop_event.wait(self._interval_seconds):
                break
        with self._lock:
            if self._state != "PAUSED_ERROR":
                self._state = "STOPPED"

    def stop(self) -> dict[str, Any]:
        with self._lock:
            event = self._stop_event
            thread = self._thread
            if event is not None:
                event.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        with self._lock:
            if not thread or not thread.is_alive():
                if self._state != "PAUSED_ERROR":
                    self._state = "STOPPED"
                self._thread = None
                self._stop_event = None
        return self.status()


paper_protection_monitor = PaperProtectionMonitor()
