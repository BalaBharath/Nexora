"""Explicitly armed, single-process automated Live-Paper worker.

Only the existing simulated MT5-quote paper ledger is used. No real order API,
account read or broker execution path is present in this service.
"""
from __future__ import annotations

import hashlib
import math
import threading
from datetime import datetime, timezone
from typing import Any

from ..core import config
from ..core.database import db_session
from .automation_store import (
    count_filled_attempts_since,
    finish_paper_attempt,
    get_control,
    record_automation_event,
    reserve_paper_attempt,
    update_control,
)
from .live_intelligence import live_intelligence_service
from .live_paper import _current_source, create_live_paper_order, live_paper_state
from .paper_circuit_breakers import get_paper_circuit_breaker_snapshot
from .paper_protection import set_protection
from .paper_protection_monitor import paper_protection_monitor
from .paper_risk_sizing import calculate_live_paper_size
from .portfolio_risk import evaluate_paper_entry
from .strategy_council import build_council_snapshot


class PaperAutomationWorker:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._stop_event: threading.Event | None = None
        self._thread: threading.Thread | None = None
        self._state = "STOPPED"
        self._started_at: str | None = None
        self._last_cycle_at: str | None = None
        self._cycle_count = 0
        self._filled_count = 0
        self._rejected_count = 0
        self._error_count = 0
        self._last_error: str | None = None
        self._last_summary: dict[str, Any] = {}
        self._armed_source: tuple[str, str] | None = None

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = bool(self._thread and self._thread.is_alive() and self._state == "RUNNING")
            return {
                "state": "RUNNING" if running else self._state,
                "running": running,
                "started_at": self._started_at,
                "last_cycle_at": self._last_cycle_at,
                "cycle_count": self._cycle_count,
                "filled_count": self._filled_count,
                "rejected_count": self._rejected_count,
                "error_count": self._error_count,
                "last_error": self._last_error,
                "last_summary": dict(self._last_summary),
                "armed_source": ({"provider_id": self._armed_source[0], "broker_label": self._armed_source[1]}
                                 if self._armed_source else None),
                "worker_scope": "LIVE_PAPER_ONLY",
                "single_process_only": True,
                "auto_start": False,
                "live_trading_enabled": False,
            }

    @staticmethod
    def _monitor_matches_controls(monitor: dict[str, Any], controls: dict[str, Any]) -> bool:
        try:
            return (
                int(monitor.get("interval_seconds")) == int(controls["protection_poll_interval_seconds"])
                and abs(float(monitor.get("slippage_bps")) - float(controls["slippage_bps"])) < 1e-9
                and abs(float(monitor.get("commission_bps_per_side")) - float(controls["commission_bps_per_side"])) < 1e-9
            )
        except (TypeError, ValueError, KeyError, OverflowError):
            return False

    def _assert_protection_monitor_healthy(self, source: tuple[str, str], controls: dict[str, Any]) -> None:
        monitor = paper_protection_monitor.status()
        if monitor.get("state") == "PAUSED_ERROR":
            raise RuntimeError("Paper protection monitor entered PAUSED_ERROR; automated entries require manual review")
        from .paper_protection import ensure_protection_schema
        ensure_protection_schema()
        with db_session() as conn:
            protected = [dict(row) for row in conn.execute(
                """SELECT p.position_id,p.provider_id,p.broker_label
                   FROM live_paper_positions p JOIN live_paper_protection r
                     ON r.position_id=p.position_id
                   WHERE p.status='OPEN' AND r.status='ACTIVE'
                   ORDER BY p.opened_at,p.position_id"""
            ).fetchall()]
        if any((str(row["provider_id"]), str(row["broker_label"])) != source for row in protected):
            raise RuntimeError("An open protected paper position belongs to a different broker/provider source")
        if protected and not monitor.get("running"):
            raise RuntimeError("Open protected paper positions exist but the local protection monitor is not running")
        if monitor.get("running") and not self._monitor_matches_controls(monitor, controls):
            raise RuntimeError("The running protection monitor cost/interval assumptions differ from saved automation controls")

    def start(self) -> dict[str, Any]:
        controls = get_control()["config"]
        if not controls.get("enabled"):
            raise ValueError("Save the automation controls with enabled=true before arming the paper worker")
        if not config.PAPER_TRADING_ENABLED:
            raise ValueError("PAPER_TRADING_ENABLED is false in local configuration")
        source = _current_source()
        if source is None:
            raise ValueError("Connect the intended MT5 broker and verify a fresh recorded quote before arming automation")
        circuit = get_paper_circuit_breaker_snapshot()
        if not circuit.get("configured") or not (circuit.get("policy") or {}).get("enabled"):
            raise ValueError("Configure and enable the existing realized daily-loss/drawdown circuit breaker before arming automation")
        if not (circuit.get("status") or {}).get("approved", False):
            raise ValueError("The realized daily-loss/drawdown circuit breaker is currently BLOCKED; review it before arming")
        with self._lock:
            if self._thread and self._thread.is_alive():
                return self.status()
            if self._state == "PAUSED_ERROR":
                raise ValueError("Worker is PAUSED_ERROR. Review automation events and run reconciliation; explicitly stop/reset before rearming.")

        monitor = paper_protection_monitor.status()
        if monitor.get("state") == "PAUSED_ERROR":
            raise ValueError("The paper protection monitor is PAUSED_ERROR. Review and recover it before enabling new automated entries.")
        if monitor.get("running") and not self._monitor_matches_controls(monitor, controls):
            raise ValueError("The protection monitor is already running with different interval/cost assumptions. Stop and explicitly reconfigure it before arming automation.")
        from .paper_recovery import reconcile_paper_automation
        reconciliation = reconcile_paper_automation()
        if reconciliation.get("status") != "CONSISTENT":
            raise ValueError("Paper ledger reconciliation requires review before automation can start")

        # A backend restart stops the process-local protection worker. Before
        # accepting new automation, re-arm protection for every already-open
        # protected paper position from this exact source. Refuse mixed-source
        # ledgers rather than silently leaving some positions unmonitored.
        from .paper_protection import ensure_protection_schema
        ensure_protection_schema()
        with db_session() as conn:
            protected = [dict(row) for row in conn.execute(
                """SELECT p.position_id,p.provider_id,p.broker_label
                   FROM live_paper_positions p JOIN live_paper_protection r
                     ON r.position_id=p.position_id
                   WHERE p.status='OPEN' AND r.status='ACTIVE'
                   ORDER BY p.opened_at,p.position_id"""
            ).fetchall()]
        mismatched = [row for row in protected
                      if (str(row["provider_id"]), str(row["broker_label"])) != source]
        if mismatched:
            raise ValueError("Open protected paper positions belong to a different broker/provider. Reconnect that source and reconcile before arming automation.")
        if protected:
            monitor = paper_protection_monitor.status()
            if monitor.get("running"):
                if not self._monitor_matches_controls(monitor, controls):
                    raise ValueError("The protection monitor is already running with different interval/cost assumptions. Stop and explicitly reconfigure it before arming automation.")
            else:
                paper_protection_monitor.start(
                    interval_seconds=int(controls["protection_poll_interval_seconds"]),
                    slippage_bps=float(controls["slippage_bps"]),
                    commission_bps_per_side=float(controls["commission_bps_per_side"]),
                )

        if _current_source() != source:
            raise ValueError("MT5 source changed while arming automation")
        with self._lock:
            self._stop_event = threading.Event()
            self._started_at = datetime.now(timezone.utc).isoformat()
            self._last_cycle_at = None
            self._last_error = None
            self._last_summary = {}
            self._state = "RUNNING"
            self._armed_source = source
            self._thread = threading.Thread(
                target=self._run,
                args=(self._stop_event,),
                name="nexora-paper-automation-worker",
                daemon=True,
            )
            self._thread.start()
        record_automation_event("PAPER_AUTOMATION_ARMED", "RUNNING",
                                payload={"provider_id": source[0], "broker_label": source[1],
                                         "controls": controls,
                                         "existing_protection_positions_rearmed": len(protected)})
        return self.status()

    def stop(self, *, disable: bool = True, acknowledge_pause: bool = False) -> dict[str, Any]:
        with self._lock:
            event = self._stop_event
            thread = self._thread
            if event is not None:
                event.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        with self._lock:
            if not thread or not thread.is_alive():
                self._thread = None
                self._stop_event = None
                if self._state == "PAUSED_ERROR" and not acknowledge_pause:
                    pass
                else:
                    self._state = "STOPPED"
                    self._armed_source = None
        if disable:
            update_control({"enabled": False})
        record_automation_event("PAPER_AUTOMATION_STOPPED", "STOPPED",
                                reason="New automated entries paused. Existing paper protection monitoring is not stopped.",
                                payload={"acknowledge_pause": acknowledge_pause})
        return self.status()

    def _pause_error(self, error: Exception) -> None:
        message = str(error)[:1000]
        with self._lock:
            self._state = "PAUSED_ERROR"
            self._error_count += 1
            self._last_error = message
        try:
            update_control({"enabled": False})
        finally:
            record_automation_event("PAPER_AUTOMATION_PAUSED_ERROR", "PAUSED_ERROR", reason=message)

    def _run(self, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            try:
                summary = self.run_cycle()
                with self._lock:
                    self._cycle_count += 1
                    self._last_cycle_at = datetime.now(timezone.utc).isoformat()
                    self._last_summary = summary
                    self._filled_count += int(summary.get("filled", 0))
                    self._rejected_count += int(summary.get("rejected", 0))
                if summary.get("status") == "DISABLED":
                    with self._lock:
                        self._state = "STOPPED"
                    break
                interval = int(get_control()["config"]["poll_interval_seconds"])
            except Exception as exc:
                self._pause_error(exc)
                break
            if stop_event.wait(interval):
                break
        with self._lock:
            if self._state == "RUNNING":
                self._state = "STOPPED"
            if self._state == "STOPPED":
                self._armed_source = None

    @staticmethod
    def _reject(attempt_id: str, candidate: dict, reason: str, details: dict | None = None) -> dict:
        finish_paper_attempt(attempt_id, "REJECTED", reason=reason, payload=details or {})
        record_automation_event("PAPER_CANDIDATE_REJECTED", "REJECTED",
                                candidate_id=str(candidate.get("candidate_id") or ""),
                                symbol=str(candidate.get("symbol") or ""), reason=reason,
                                payload=details or {})
        return {"filled": 0, "rejected": 1, "reason": reason}

    def _process_candidate(self, evaluation: dict, source: tuple[str, str], controls: dict) -> dict:
        candidate = evaluation["candidate"]
        symbol = str(candidate.get("symbol") or "")
        direction = str(candidate.get("direction") or "").upper()
        candidate_id = str(candidate.get("candidate_id") or "")
        if not candidate_id or not symbol or direction not in {"LONG", "SHORT"}:
            return {"filled": 0, "rejected": 1, "reason": "INVALID_RESEARCH_CANDIDATE_SHAPE"}
        key_raw = "\x1f".join((source[0], source[1], candidate_id))
        candidate_key = hashlib.sha256(key_raw.encode("utf-8")).hexdigest()
        inserted, attempt_id = reserve_paper_attempt(
            candidate_key=candidate_key, candidate_id=candidate_id,
            provider_id=source[0], broker_label=source[1], symbol=symbol,
            direction=direction, payload={"signal_strength": candidate.get("signal_strength"),
                                          "strategy_id": candidate.get("strategy_id")},
        )
        if not inserted:
            return {"filled": 0, "rejected": 0, "duplicate": 1}
        try:
            strength = float(candidate.get("signal_strength"))
        except (TypeError, ValueError, OverflowError):
            strength = float("nan")
        if not math.isfinite(strength) or not 0.0 <= strength <= 1.0:
            return self._reject(attempt_id, candidate, "INVALID_RULE_STRENGTH",
                                {"signal_strength": candidate.get("signal_strength")})
        if strength < float(controls["minimum_rule_strength"]):
            return self._reject(attempt_id, candidate, "RULE_STRENGTH_BELOW_CONFIGURED_THRESHOLD",
                                {"signal_strength": strength})
        if not evaluation.get("qualified_for_risk_review"):
            return self._reject(attempt_id, candidate, "SPECIALIST_COUNCIL_DID_NOT_QUALIFY",
                                {"council": evaluation})

        quote = evaluation.get("quote") or {}
        # The council evaluation is enriched with the exact pair snapshot by run_cycle.
        bid = float(quote.get("bid") or 0)
        ask = float(quote.get("ask") or 0)
        if not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask < bid:
            return self._reject(attempt_id, candidate, "CURRENT_TWO_SIDED_QUOTE_INVALID")
        mid = (bid + ask) / 2.0
        spread_bps = (ask - bid) / mid * 10000.0
        if spread_bps > float(controls["maximum_spread_bps"]):
            return self._reject(attempt_id, candidate, "SPREAD_ABOVE_CONFIGURED_LIMIT",
                                {"spread_bps": spread_bps})

        utc_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        if count_filled_attempts_since(utc_start) >= int(controls["maximum_trades_per_utc_day"]):
            return self._reject(attempt_id, candidate, "MAXIMUM_DAILY_AUTOMATED_TRADES_REACHED")

        with db_session() as conn:
            open_positions = [dict(row) for row in conn.execute(
                """SELECT position_id,symbol,provider_id,broker_label FROM live_paper_positions
                   WHERE status='OPEN' AND provider_id=? AND broker_label=? ORDER BY opened_at""",
                source,
            ).fetchall()]
        if len(open_positions) >= int(controls["maximum_open_positions"]):
            return self._reject(attempt_id, candidate, "AUTOMATION_OPEN_POSITION_LIMIT_REACHED",
                                {"open_position_count": len(open_positions)})
        if any(str(row["symbol"]) == symbol for row in open_positions):
            return self._reject(attempt_id, candidate, "PAIR_ALREADY_HAS_AN_OPEN_POSITION")

        features = evaluation.get("features") or {}
        atr = float(features.get("atr14") or 0.0)
        if not math.isfinite(atr) or atr <= 0:
            return self._reject(attempt_id, candidate, "ATR_NOT_READY_FOR_PROTECTIVE_LEVELS")
        side = direction
        entry_reference = ask if side == "LONG" else bid
        stop_distance = max(atr * float(controls["stop_atr_multiple"]), (ask - bid) * 3.0,
                            entry_reference * 0.0002)
        if side == "LONG":
            stop_price = bid - stop_distance
            target_price = bid + stop_distance * float(controls["target_r_multiple"])
        else:
            stop_price = ask + stop_distance
            target_price = ask - stop_distance * float(controls["target_r_multiple"])
        if stop_price <= 0 or target_price <= 0:
            return self._reject(attempt_id, candidate, "PROTECTIVE_LEVEL_CALCULATION_INVALID")

        # The existing circuit-breaker policy supplies the paper-equity baseline.
        circuit = get_paper_circuit_breaker_snapshot()
        policy = circuit.get("policy") or {}
        if not circuit.get("configured") or not policy.get("enabled"):
            return self._reject(attempt_id, candidate, "REALIZED_LOSS_AND_DRAWDOWN_CIRCUIT_BREAKER_NOT_ENABLED")
        if _current_source() != source:
            return self._reject(attempt_id, candidate, "ACTIVE_BROKER_SOURCE_CHANGED_DURING_EVALUATION")
        sizing = calculate_live_paper_size(
            symbol=symbol, side=side, account_equity_usd=float(policy["account_equity_usd"]),
            risk_percent=float(controls["risk_percent"]), stop_loss_price=stop_price,
        )
        quote_source = sizing.get("quote_source") or {}
        if (quote_source.get("provider_id"), quote_source.get("broker_label")) != source:
            return self._reject(attempt_id, candidate, "SIZING_QUOTE_SOURCE_MISMATCH")
        if not sizing.get("position_preflight_approved"):
            return self._reject(attempt_id, candidate, "PORTFOLIO_RISK_PREFLIGHT_REJECTED",
                                {"reasons": sizing.get("position_preflight_reasons", [])})
        quantity = min(int(sizing["quantity_units"]), int(controls["maximum_quantity_units"]))
        preflight = evaluate_paper_entry(symbol=symbol, side=side, quantity_units=quantity)
        if not preflight.get("approved"):
            return self._reject(attempt_id, candidate, "PORTFOLIO_RISK_GOVERNOR_REJECTED",
                                {"reasons": preflight.get("reasons", [])})

        order_key = "nexora-auto-" + candidate_key[:48]
        latest_controls = get_control()["config"]
        if not latest_controls.get("enabled"):
            return self._reject(attempt_id, candidate, "AUTOMATION_DISABLED_BEFORE_PAPER_ORDER")
        if self._stop_event is not None and self._stop_event.is_set():
            return self._reject(attempt_id, candidate, "AUTOMATION_STOP_REQUESTED_BEFORE_PAPER_ORDER")
        if _current_source() != source:
            return self._reject(attempt_id, candidate, "ACTIVE_BROKER_SOURCE_CHANGED_BEFORE_ORDER")
        placed = create_live_paper_order(
            symbol=symbol, side=side, quantity_units=quantity,
            slippage_bps=float(controls["slippage_bps"]),
            commission_bps_per_side=float(controls["commission_bps_per_side"]),
            idempotency_key=order_key,
        )
        position = placed.get("position") or {}
        position_id = str(position.get("position_id") or "")
        order_id = str((placed.get("order") or {}).get("order_id") or "")
        if not position_id:
            finish_paper_attempt(attempt_id, "ORDER_RESULT_INCOMPLETE", reason="Paper order returned without a position identifier.", order_id=order_id)
            raise RuntimeError("Paper order result did not include a position identifier")

        try:
            protection = set_protection(position_id=position_id,
                                        stop_loss_price=stop_price,
                                        take_profit_price=target_price)
            monitor = paper_protection_monitor.status()
            if monitor.get("state") == "PAUSED_ERROR":
                raise RuntimeError("Existing protection monitor is PAUSED_ERROR; manual review is required")
            if monitor.get("running") and not self._monitor_matches_controls(monitor, controls):
                raise RuntimeError("Existing protection monitor uses different interval/cost assumptions")
            if not monitor.get("running"):
                paper_protection_monitor.start(
                    interval_seconds=int(controls["protection_poll_interval_seconds"]),
                    slippage_bps=float(controls["slippage_bps"]),
                    commission_bps_per_side=float(controls["commission_bps_per_side"]),
                )
        except Exception as exc:
            # Attempt an immediate simulated close if protection could not be attached/monitored.
            close_error = None
            try:
                from .live_paper import close_live_paper_position
                close_live_paper_position(
                    position_id=position_id,
                    slippage_bps=float(controls["slippage_bps"]),
                    commission_bps_per_side=float(controls["commission_bps_per_side"]),
                    idempotency_key="nexora-protection-fail-" + candidate_key[:40],
                )
            except Exception as close_exc:
                close_error = str(close_exc)[:500]
            state = "CLOSED_PROTECTION_FAILURE" if close_error is None else "CRITICAL_UNPROTECTED_POSITION"
            finish_paper_attempt(attempt_id, state, reason=str(exc)[:500], order_id=order_id,
                                 position_id=position_id, payload={"close_error": close_error})
            record_automation_event(state, "PAUSED_ERROR", candidate_id=candidate_id,
                                    symbol=symbol, reason=str(exc)[:500],
                                    payload={"position_id": position_id, "close_error": close_error})
            raise RuntimeError("Protection could not be attached and monitored; automation paused for manual review. " +
                               ("Immediate simulated close also failed: " + close_error if close_error else "Position was closed through the existing paper path."))

        finish_paper_attempt(attempt_id, "FILLED_PROTECTED", order_id=order_id,
                             position_id=position_id,
                             payload={"stop_loss_price": stop_price, "take_profit_price": target_price,
                                      "quantity_units": quantity, "signal_strength": strength,
                                      "protection_status": protection.get("status", "ACTIVE")})
        record_automation_event("PAPER_AUTOMATED_ENTRY", "FILLED_PROTECTED",
                                candidate_id=candidate_id, symbol=symbol,
                                reason="Specialist council and independent portfolio risk checks passed.",
                                payload={"order_id": order_id, "position_id": position_id,
                                         "stop_loss_price": stop_price, "take_profit_price": target_price,
                                         "quantity_units": quantity, "provider_id": source[0],
                                         "broker_label": source[1]})
        return {"filled": 1, "rejected": 0, "position_id": position_id,
                "order_id": order_id, "symbol": symbol}

    def run_cycle(self) -> dict[str, Any]:
        controls = get_control()["config"]
        if not controls.get("enabled"):
            return {"status": "DISABLED", "filled": 0, "rejected": 0}
        source = _current_source()
        if source is None:
            raise RuntimeError("MT5 disconnected; automated new entries paused")
        with self._lock:
            armed_source = self._armed_source
        if armed_source is None:
            raise RuntimeError("Automation worker has no armed broker/provider identity; stop and explicitly re-arm")
        if source != armed_source:
            raise RuntimeError("Connected broker/provider changed after arming; new entries paused until the worker is explicitly re-armed")
        snapshot = build_council_snapshot("1m", float(controls["maximum_spread_bps"]))
        if not snapshot.get("active_adapter_connected"):
            raise RuntimeError("Live intelligence did not confirm the active MT5 adapter")
        if (snapshot.get("source_provider_id"), snapshot.get("source_broker_label")) != source:
            raise RuntimeError("Active MT5 source changed during the strategy-council snapshot")
        self._assert_protection_monitor_healthy(source, controls)
        candidates = []
        by_symbol = {str(item.get("symbol")): item for item in snapshot.get("items", [])}
        for evaluation in snapshot.get("evaluations", []):
            symbol = str(evaluation.get("symbol") or (evaluation.get("candidate") or {}).get("symbol") or "")
            item = by_symbol.get(symbol) or {}
            enriched = dict(evaluation)
            enriched["quote"] = item.get("last_quote")
            enriched["features"] = item.get("features") or {}
            enriched["data_state"] = item.get("data_state")
            enriched["provider_id"] = item.get("provider_id")
            enriched["broker_label"] = item.get("broker_label")
            candidates.append(enriched)
        candidates.sort(key=lambda row: float((row.get("candidate") or {}).get("signal_strength") or 0), reverse=True)
        summary = {"status": "NO_QUALIFIED_CANDIDATES", "filled": 0, "rejected": 0,
                   "candidate_count": len(candidates), "qualified_count": sum(bool(x.get("qualified_for_risk_review")) for x in candidates)}
        for evaluation in candidates:
            if self._stop_event is not None and self._stop_event.is_set():
                summary["status"] = "STOP_REQUESTED"
                break
            if not get_control()["config"].get("enabled"):
                summary["status"] = "DISABLED"
                break
            result = self._process_candidate(evaluation, source, controls)
            summary["filled"] += int(result.get("filled", 0))
            summary["rejected"] += int(result.get("rejected", 0))
            if result.get("filled"):
                summary.update({"status": "PAPER_ORDER_FILLED", **result})
                break
        if summary["filled"] == 0 and summary["rejected"]:
            summary["status"] = "CANDIDATES_REJECTED"
        return summary


paper_automation_worker = PaperAutomationWorker()
