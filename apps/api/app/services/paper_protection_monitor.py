"""Explicitly armed, paper-only protective-level sweep and monitor.

The monitor is process-local, never auto-starts, and uses existing fresh-quote
paper-close logic. It is stopped on MT5 disconnect and API shutdown.
"""
from __future__ import annotations

import math
import threading
from datetime import datetime, timezone
from typing import Any

from pathlib import Path

from ..core.database import db_session
from .live_paper import _current_source, _quote
from .paper_protection import check_and_execute_protection, list_protections, protection_trigger

_SWEEP_LOCK = threading.Lock()


def _validate_cost(name: str, value: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number between 0 and 1000") from exc
    if not math.isfinite(parsed) or not 0 <= parsed <= 1000:
        raise ValueError(f"{name} must be a finite number between 0 and 1000")
    return parsed


def _list_unified_protections() -> list[dict[str, Any]]:
    """List open shared-ledger Live-Paper positions with protective levels."""
    from ..core.config import DB_PATH

    if not Path(DB_PATH).exists():
        return []
    from .unified_paper import _ensure_schema

    _ensure_schema()
    with db_session() as conn:
        rows = conn.execute(
            """SELECT position_id,symbol,side,open_quantity_units,provider_id,broker_label,
                      stop_loss_price,take_profit_price,status
               FROM paper_engine_positions
               WHERE mode='LIVE_PAPER' AND status='PROTECTED' AND open_quantity_units>0
                 AND (stop_loss_price IS NOT NULL OR take_profit_price IS NOT NULL)
               ORDER BY opened_at,position_id"""
        ).fetchall()
    return [dict(row) for row in rows]


def _close_unified_paper_position(*, position_id: str, idempotency_key: str,
                                  slippage_bps: float,
                                  commission_bps_per_side: float,
                                  decision_time: str) -> dict[str, Any]:
    from .unified_paper import close_paper_position

    return close_paper_position(
        position_id=position_id,
        idempotency_key=idempotency_key,
        slippage_bps_per_side=slippage_bps,
        commission_bps_per_side=commission_bps_per_side,
        decision_time=decision_time,
    )


def _record_unified_protection_event(*, order_id: str | None, position_id: str,
                                     event_type: str, event_time: str,
                                     payload: dict[str, Any]) -> None:
    from .unified_paper import _event

    with db_session() as conn:
        _event(
            conn, order_id=order_id, position_id=position_id, mode="LIVE_PAPER",
            event_type=event_type, event_time=event_time, payload=payload,
        )


def _check_unified_protection(*, item: dict[str, Any], slippage_bps: float,
                              commission_bps_per_side: float) -> dict[str, Any]:
    source = _current_source()
    if source is None:
        raise ValueError("Connect the original MT5 broker before checking unified Live-Paper protection")
    if (str(item.get("provider_id") or ""), str(item.get("broker_label") or "")) != source:
        raise ValueError("Reconnect the original provider and broker source for this protected unified position")
    with db_session() as conn:
        quote = _quote(conn, str(item["symbol"]), *source)
    trigger = protection_trigger(
        side=str(item["side"]), bid=float(quote["bid"]), ask=float(quote["ask"]),
        stop_loss_price=item.get("stop_loss_price"),
        take_profit_price=item.get("take_profit_price"),
    )
    if not trigger["triggered"]:
        return {
            "triggered": False,
            "reason": None,
            "position_id": item["position_id"],
            "executable_price": trigger["executable_price"],
            "price_side": trigger["price_side"],
            "quote_tick_id": quote.get("tick_id"),
            "quote_age_seconds": quote.get("age_seconds"),
            "live_trading_enabled": False,
        }

    decision_time = str(quote.get("event_time") or "")
    if not decision_time:
        raise ValueError("The protective trigger quote has no event timestamp; close was not submitted.")
    import hashlib
    reason = str(trigger["reason"])
    key = "unified-protection-" + hashlib.sha256(
        f"{item['position_id']}:{reason}".encode("utf-8")
    ).hexdigest()[:48]
    closed = _close_unified_paper_position(
        position_id=str(item["position_id"]),
        idempotency_key=key,
        slippage_bps=slippage_bps,
        commission_bps_per_side=commission_bps_per_side,
        decision_time=decision_time,
    )
    _record_unified_protection_event(
        order_id=(closed.get("order") or {}).get("order_id"),
        position_id=str(item["position_id"]),
        event_type=f"PROTECTION_{reason}",
        event_time=str(quote.get("event_time") or datetime.now(timezone.utc).isoformat()),
        payload={
            "symbol": item["symbol"], "trigger_price": trigger["executable_price"],
            "price_side": trigger["price_side"], "trigger_quote_tick_id": quote.get("tick_id"),
            "slippage_bps": slippage_bps,
            "commission_bps_per_side": commission_bps_per_side,
            "fill_id": (closed.get("fill") or {}).get("fill_id"),
        },
    )
    return {
        "triggered": True,
        "reason": reason,
        "trigger_price": trigger["executable_price"],
        "price_side": trigger["price_side"],
        "trigger_quote_tick_id": quote.get("tick_id"),
        "order": closed.get("order"),
        "fill": closed.get("fill"),
        "position": closed.get("position"),
        "simulated_only": True,
        "live_trading_enabled": False,
    }


def check_all_protections(*, slippage_bps: float,
                          commission_bps_per_side: float) -> dict[str, Any]:
    """Check active legacy and unified Live-Paper protections once."""
    slip = _validate_cost("slippage_bps", slippage_bps)
    commission = _validate_cost("commission_bps_per_side", commission_bps_per_side)
    with _SWEEP_LOCK:
        legacy_active = [item for item in list_protections().get("items", [])
                         if item.get("protection_status") == "ACTIVE"]
        unified_active = _list_unified_protections()
        results: list[dict[str, Any]] = []
        for item in legacy_active:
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
                    "ledger": "LEGACY_LIVE_PAPER",
                    "status": "TRIGGERED" if result.get("triggered") else "CHECKED",
                    "result": result,
                })
            except Exception as exc:
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "ledger": "LEGACY_LIVE_PAPER",
                    "status": "ERROR",
                    "error": str(exc)[:500],
                })
        for item in unified_active:
            position_id = str(item["position_id"])
            try:
                result = _check_unified_protection(
                    item=item,
                    slippage_bps=slip,
                    commission_bps_per_side=commission,
                )
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "ledger": "UNIFIED_PAPER_ENGINE",
                    "status": "TRIGGERED" if result.get("triggered") else "CHECKED",
                    "result": result,
                })
            except Exception as exc:
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "ledger": "UNIFIED_PAPER_ENGINE",
                    "status": "ERROR",
                    "error": str(exc)[:500],
                })
        triggered = sum(row["status"] == "TRIGGERED" for row in results)
        errors = sum(row["status"] == "ERROR" for row in results)
        return {
            "status": "PARTIAL" if errors else "COMPLETE",
            "protected_position_count": len(legacy_active) + len(unified_active),
            "legacy_protected_position_count": len(legacy_active),
            "unified_protected_position_count": len(unified_active),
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
        unified_active = [item for item in _list_unified_protections()
                          if (str(item.get("provider_id") or ""),
                              str(item.get("broker_label") or "")) == source]
        if not active and not unified_active:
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
