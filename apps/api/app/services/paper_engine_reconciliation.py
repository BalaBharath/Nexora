"""Read-only consistency checks and append-only audit runs for the paper engine.

The existing order, fill, event, and position ledgers remain authoritative. This
service never repairs or rewrites them; it records a separate reconciliation report.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from uuid import uuid4

from ..core.database import db_session
from .unified_paper import _ensure_schema

SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_engine_reconciliation_runs (
 run_id TEXT PRIMARY KEY,
 checked_at TEXT NOT NULL,
 status TEXT NOT NULL,
 orders_checked INTEGER NOT NULL,
 positions_checked INTEGER NOT NULL,
 fills_checked INTEGER NOT NULL,
 events_checked INTEGER NOT NULL,
 pending_orders INTEGER NOT NULL,
 open_positions INTEGER NOT NULL,
 findings_count INTEGER NOT NULL,
 errors_count INTEGER NOT NULL,
 snapshot_sha256 TEXT NOT NULL,
 findings_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paper_engine_reconciliation_checked
 ON paper_engine_reconciliation_runs(checked_at DESC);
CREATE TRIGGER IF NOT EXISTS paper_engine_reconciliation_no_update
 BEFORE UPDATE ON paper_engine_reconciliation_runs
 BEGIN SELECT RAISE(ABORT, 'paper_engine_reconciliation_runs are append-only'); END;
CREATE TRIGGER IF NOT EXISTS paper_engine_reconciliation_no_delete
 BEFORE DELETE ON paper_engine_reconciliation_runs
 BEGIN SELECT RAISE(ABORT, 'paper_engine_reconciliation_runs are append-only'); END;
"""

_TOL = 1e-8
_PENDING = {"SUBMITTED", "ACCEPTED", "PARTIALLY_FILLED"}
_OPEN = {"OPEN", "PROTECTED", "PARTIALLY_CLOSED"}


def _ensure_reconciliation_schema() -> None:
    with db_session() as conn:
        conn.executescript(SCHEMA)


def _number(value) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) else None


def _equal(left, right) -> bool:
    a, b = _number(left), _number(right)
    return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-7, abs_tol=_TOL)


def _issue(findings: list[dict], code: str, entity_type: str, entity_id: str,
           message: str, *, expected=None, actual=None, severity: str = "ERROR") -> None:
    item = {
        "code": code, "severity": severity, "entity_type": entity_type,
        "entity_id": str(entity_id), "message": message,
    }
    if expected is not None:
        item["expected"] = expected
    if actual is not None:
        item["actual"] = actual
    findings.append(item)


def _json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _reconcile(orders: list[dict], positions: list[dict], fills: list[dict],
               events: list[dict]) -> list[dict]:
    findings: list[dict] = []
    orders_by_id = {str(x["order_id"]): x for x in orders}
    positions_by_id = {str(x["position_id"]): x for x in positions}
    fills_by_order: dict[str, list[dict]] = {}
    fills_by_position: dict[str, list[dict]] = {}

    for fill in fills:
        fill_id = str(fill.get("fill_id") or "unknown")
        order_id = str(fill.get("order_id") or "")
        position_id = str(fill.get("position_id") or "")
        order = orders_by_id.get(order_id)
        position = positions_by_id.get(position_id)
        if order is None:
            _issue(findings, "ORPHAN_FILL_ORDER", "fill", fill_id,
                   "Fill references an order that does not exist.", actual=order_id)
        else:
            fills_by_order.setdefault(order_id, []).append(fill)
            if str(fill.get("mode")) != str(order.get("mode")):
                _issue(findings, "FILL_ORDER_MODE_MISMATCH", "fill", fill_id,
                       "Fill mode differs from its order mode.", expected=order.get("mode"), actual=fill.get("mode"))
            if str(fill.get("fill_type")) != str(order.get("purpose")):
                _issue(findings, "FILL_PURPOSE_MISMATCH", "fill", fill_id,
                       "Fill type differs from its order purpose.", expected=order.get("purpose"), actual=fill.get("fill_type"))
            if order.get("position_id") and str(order.get("position_id")) != position_id:
                _issue(findings, "FILL_ORDER_POSITION_MISMATCH", "fill", fill_id,
                       "Fill position differs from the position stored on its order.",
                       expected=order.get("position_id"), actual=position_id)
        if position is None:
            _issue(findings, "ORPHAN_FILL_POSITION", "fill", fill_id,
                   "Fill references a position that does not exist.", actual=position_id)
        else:
            fills_by_position.setdefault(position_id, []).append(fill)
            if str(fill.get("mode")) != str(position.get("mode")):
                _issue(findings, "FILL_POSITION_MODE_MISMATCH", "fill", fill_id,
                       "Fill mode differs from its position mode.", expected=position.get("mode"), actual=fill.get("mode"))
            if str(fill.get("symbol")) != str(position.get("symbol")):
                _issue(findings, "FILL_POSITION_SYMBOL_MISMATCH", "fill", fill_id,
                       "Fill symbol differs from its position symbol.", expected=position.get("symbol"), actual=fill.get("symbol"))
            expected_side = position.get("side") if fill.get("fill_type") == "ENTRY" else (
                "SHORT" if position.get("side") == "LONG" else "LONG"
            )
            if str(fill.get("side")) != str(expected_side):
                _issue(findings, "FILL_POSITION_SIDE_MISMATCH", "fill", fill_id,
                       "Fill side does not match the position's entry/exit direction.",
                       expected=expected_side, actual=fill.get("side"))
        quantity = _number(fill.get("quantity_units"))
        price = _number(fill.get("fill_price"))
        commission = _number(fill.get("commission"))
        if quantity is None or quantity <= 0:
            _issue(findings, "INVALID_FILL_QUANTITY", "fill", fill_id,
                   "Fill quantity must be a finite positive number.", actual=fill.get("quantity_units"))
        if price is None or price <= 0:
            _issue(findings, "INVALID_FILL_PRICE", "fill", fill_id,
                   "Fill price must be a finite positive number.", actual=fill.get("fill_price"))
        if commission is None or commission < 0:
            _issue(findings, "INVALID_FILL_COMMISSION", "fill", fill_id,
                   "Fill commission must be a finite non-negative number.", actual=fill.get("commission"))
        if str(fill.get("mode")) == "LIVE_REAL":
            _issue(findings, "REAL_EXECUTION_RECORD_PRESENT", "fill", fill_id,
                   "A real-execution record exists in a paper-only ledger.")

    for order in orders:
        order_id = str(order["order_id"])
        matching = fills_by_order.get(order_id, [])
        summed = sum((_number(f.get("quantity_units")) or 0.0) for f in matching)
        recorded = _number(order.get("filled_quantity"))
        requested = _number(order.get("requested_quantity"))
        if recorded is None or requested is None or requested <= 0 or recorded < -_TOL:
            _issue(findings, "INVALID_ORDER_QUANTITY", "order", order_id,
                   "Order requested/filled quantities are invalid.",
                   expected="finite requested > 0 and filled >= 0",
                   actual={"requested": order.get("requested_quantity"), "filled": order.get("filled_quantity")})
        elif not _equal(summed, recorded):
            _issue(findings, "ORDER_FILL_QUANTITY_MISMATCH", "order", order_id,
                   "Order filled quantity does not equal the sum of its recorded fills.",
                   expected=summed, actual=recorded)
        if requested is not None and summed > requested + max(_TOL, abs(requested) * 1e-7):
            _issue(findings, "ORDER_OVERFILLED", "order", order_id,
                   "Recorded fills exceed the order's requested quantity.", expected=requested, actual=summed)
        if matching and recorded is not None:
            weighted = sum(((_number(f.get("fill_price")) or 0.0) *
                            (_number(f.get("quantity_units")) or 0.0)) for f in matching)
            expected_average = weighted / summed if summed > 0 else None
            if expected_average is not None and not _equal(expected_average, order.get("average_fill_price")):
                _issue(findings, "ORDER_AVERAGE_PRICE_MISMATCH", "order", order_id,
                       "Order average fill price differs from the weighted average of its fills.",
                       expected=expected_average, actual=order.get("average_fill_price"))
        status = str(order.get("status") or "")
        if status == "FILLED" and requested is not None and not _equal(summed, requested):
            _issue(findings, "ORDER_FILLED_STATUS_MISMATCH", "order", order_id,
                   "Order is marked FILLED but its recorded fills do not complete the requested quantity.",
                   expected=requested, actual=summed)
        if status == "PARTIALLY_FILLED" and requested is not None and not (summed > _TOL and summed < requested - _TOL):
            _issue(findings, "ORDER_PARTIAL_STATUS_MISMATCH", "order", order_id,
                   "Order is marked PARTIALLY_FILLED but its fill total is zero or already complete.",
                   expected=f"greater than 0 and less than {requested}", actual=summed)
        if status in {"ACCEPTED", "SUBMITTED", "REJECTED"} and summed > _TOL:
            _issue(findings, "ORDER_UNFILLED_STATUS_HAS_FILLS", "order", order_id,
                   "Order has recorded fills but remains in a status that should have no fills.",
                   expected=0, actual=summed)
        if status == "REJECTED" and summed > _TOL:
            _issue(findings, "REJECTED_ORDER_HAS_FILLS", "order", order_id,
                   "A rejected order contains recorded fills.", expected=0, actual=summed)
        if str(order.get("mode")) == "LIVE_REAL":
            _issue(findings, "REAL_EXECUTION_ORDER_PRESENT", "order", order_id,
                   "A real-execution order exists in a paper-only ledger.")

    for position in positions:
        position_id = str(position["position_id"])
        related = fills_by_position.get(position_id, [])
        entries = [f for f in related if str(f.get("fill_type")) == "ENTRY"]
        exits = [f for f in related if str(f.get("fill_type")) == "EXIT"]
        if not entries:
            _issue(findings, "POSITION_WITHOUT_ENTRY_FILLS", "position", position_id,
                   "Position has no corresponding entry fill records.")
        entry_quantity = sum((_number(f.get("quantity_units")) or 0.0) for f in entries)
        exit_quantity = sum((_number(f.get("quantity_units")) or 0.0) for f in exits)
        expected_open = entry_quantity - exit_quantity
        if position.get("order_id") not in orders_by_id:
            _issue(findings, "ORPHAN_POSITION_ORDER", "position", position_id,
                   "Position's originating order does not exist.", actual=position.get("order_id"))
        if not _equal(entry_quantity, position.get("quantity_units")):
            _issue(findings, "POSITION_ENTRY_QUANTITY_MISMATCH", "position", position_id,
                   "Position total quantity differs from its entry fills.",
                   expected=entry_quantity, actual=position.get("quantity_units"))
        if expected_open < -_TOL:
            _issue(findings, "POSITION_OVER_EXITED", "position", position_id,
                   "Recorded exit fills exceed recorded entry quantity.", expected=entry_quantity, actual=exit_quantity)
        if not _equal(max(0.0, expected_open), position.get("open_quantity_units")):
            _issue(findings, "POSITION_OPEN_QUANTITY_MISMATCH", "position", position_id,
                   "Position open quantity differs from entry fills minus exit fills.",
                   expected=max(0.0, expected_open), actual=position.get("open_quantity_units"))
        if entry_quantity > 0:
            weighted_entry = sum(((_number(f.get("fill_price")) or 0.0) *
                                  (_number(f.get("quantity_units")) or 0.0)) for f in entries) / entry_quantity
            if not _equal(weighted_entry, position.get("average_entry_price")):
                _issue(findings, "POSITION_AVERAGE_ENTRY_MISMATCH", "position", position_id,
                       "Position average entry price differs from the weighted entry fills.",
                       expected=weighted_entry, actual=position.get("average_entry_price"))
        expected_entry_commission = sum((_number(f.get("commission")) or 0.0) for f in entries)
        expected_exit_commission = sum((_number(f.get("commission")) or 0.0) for f in exits)
        if not _equal(expected_entry_commission, position.get("entry_commission")):
            _issue(findings, "POSITION_ENTRY_COMMISSION_MISMATCH", "position", position_id,
                   "Position entry commission differs from entry fills.",
                   expected=expected_entry_commission, actual=position.get("entry_commission"))
        if not _equal(expected_exit_commission, position.get("exit_commission")):
            _issue(findings, "POSITION_EXIT_COMMISSION_MISMATCH", "position", position_id,
                   "Position exit commission differs from exit fills.",
                   expected=expected_exit_commission, actual=position.get("exit_commission"))
        average_entry = _number(position.get("average_entry_price"))
        if average_entry is not None:
            expected_gross = 0.0
            for fill in exits:
                q = _number(fill.get("quantity_units")) or 0.0
                p = _number(fill.get("fill_price")) or 0.0
                expected_gross += ((p - average_entry) * q if position.get("side") == "LONG"
                                   else (average_entry - p) * q)
            if not _equal(expected_gross, position.get("realized_gross_pnl")):
                _issue(findings, "POSITION_REALIZED_GROSS_MISMATCH", "position", position_id,
                       "Position realized gross P&L differs from its exit fills.",
                       expected=expected_gross, actual=position.get("realized_gross_pnl"))
        open_quantity = _number(position.get("open_quantity_units"))
        status = str(position.get("status") or "")
        if open_quantity is not None:
            if open_quantity <= _TOL and status != "CLOSED":
                _issue(findings, "POSITION_STATUS_QUANTITY_MISMATCH", "position", position_id,
                       "A position with no remaining quantity is not marked CLOSED.", expected="CLOSED", actual=status)
            elif open_quantity > _TOL and status not in _OPEN:
                _issue(findings, "POSITION_STATUS_QUANTITY_MISMATCH", "position", position_id,
                       "A position with remaining quantity has an incompatible status.",
                       expected=sorted(_OPEN), actual=status)
        if str(position.get("mode")) == "LIVE_REAL":
            _issue(findings, "REAL_EXECUTION_POSITION_PRESENT", "position", position_id,
                   "A real-execution position exists in a paper-only ledger.")

    for event in events:
        event_id = str(event.get("event_id") or "unknown")
        order_id = event.get("order_id")
        position_id = event.get("position_id")
        linked_order = orders_by_id.get(str(order_id)) if order_id else None
        linked_position = positions_by_id.get(str(position_id)) if position_id else None
        if order_id and linked_order is None:
            _issue(findings, "ORPHAN_EVENT_ORDER", "event", event_id,
                   "Event references an order that does not exist.", actual=order_id)
        if position_id and linked_position is None:
            _issue(findings, "ORPHAN_EVENT_POSITION", "event", event_id,
                   "Event references a position that does not exist.", actual=position_id)
        if linked_order and str(event.get("mode")) != str(linked_order.get("mode")):
            _issue(findings, "EVENT_ORDER_MODE_MISMATCH", "event", event_id,
                   "Event mode differs from its linked order.", expected=linked_order.get("mode"), actual=event.get("mode"))
        if linked_position and str(event.get("mode")) != str(linked_position.get("mode")):
            _issue(findings, "EVENT_POSITION_MODE_MISMATCH", "event", event_id,
                   "Event mode differs from its linked position.", expected=linked_position.get("mode"), actual=event.get("mode"))
        if str(event.get("mode")) == "LIVE_REAL":
            _issue(findings, "REAL_EXECUTION_EVENT_PRESENT", "event", event_id,
                   "A real-execution event exists in a paper-only ledger.")

    return findings


def run_paper_engine_reconciliation() -> dict:
    """Audit the full paper ledger and append one immutable report; do not repair it."""
    _ensure_schema()
    _ensure_reconciliation_schema()
    checked_at = datetime.now(timezone.utc).isoformat()
    run_id = str(uuid4())
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        orders = [dict(x) for x in conn.execute("SELECT * FROM paper_engine_orders ORDER BY order_id").fetchall()]
        positions = [dict(x) for x in conn.execute("SELECT * FROM paper_engine_positions ORDER BY position_id").fetchall()]
        fills = [dict(x) for x in conn.execute("SELECT * FROM paper_engine_fills ORDER BY fill_id").fetchall()]
        events = [dict(x) for x in conn.execute("SELECT * FROM paper_engine_events ORDER BY event_id").fetchall()]
        findings = _reconcile(orders, positions, fills, events)
        status = "INCONSISTENT" if any(x["severity"] == "ERROR" for x in findings) else "CONSISTENT"
        pending_orders = sum(1 for x in orders if str(x.get("status")) in _PENDING)
        open_positions = sum(1 for x in positions if str(x.get("status")) in _OPEN)
        snapshot = {"orders": orders, "positions": positions, "fills": fills, "events": events}
        snapshot_sha256 = hashlib.sha256(
            json.dumps(_json_safe(snapshot), sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()
        summary = {
            "orders_checked": len(orders), "positions_checked": len(positions),
            "fills_checked": len(fills), "events_checked": len(events),
            "pending_orders": pending_orders, "open_positions": open_positions,
            "findings_count": len(findings), "errors_count": sum(1 for x in findings if x["severity"] == "ERROR"),
        }
        conn.execute(
            """INSERT INTO paper_engine_reconciliation_runs
               (run_id,checked_at,status,orders_checked,positions_checked,fills_checked,events_checked,
                pending_orders,open_positions,findings_count,errors_count,snapshot_sha256,findings_json)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (run_id, checked_at, status, summary["orders_checked"], summary["positions_checked"],
             summary["fills_checked"], summary["events_checked"], summary["pending_orders"],
             summary["open_positions"], summary["findings_count"], summary["errors_count"],
             snapshot_sha256, json.dumps(_json_safe(findings), sort_keys=True)),
        )
    return {
        "run_id": run_id, "checked_at": checked_at, "status": status,
        "summary": summary, "findings": findings, "snapshot_sha256": snapshot_sha256,
        "ledger_mutated": False, "simulated_only": True, "live_trading_enabled": False,
    }


def list_paper_engine_reconciliation_runs(limit: int = 50) -> dict:
    _ensure_reconciliation_schema()
    try:
        bounded = int(limit)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("limit must be an integer between 1 and 200") from exc
    if not 1 <= bounded <= 200:
        raise ValueError("limit must be an integer between 1 and 200")
    with db_session() as conn:
        rows = conn.execute(
            """SELECT run_id,checked_at,status,orders_checked,positions_checked,fills_checked,
                      events_checked,pending_orders,open_positions,findings_count,errors_count,snapshot_sha256
               FROM paper_engine_reconciliation_runs ORDER BY checked_at DESC,run_id DESC LIMIT ?""",
            (bounded,),
        ).fetchall()
    return {"runs": [dict(x) for x in rows], "count": len(rows),
            "simulated_only": True, "live_trading_enabled": False}


def get_paper_engine_reconciliation_run(run_id: str) -> dict | None:
    _ensure_reconciliation_schema()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM paper_engine_reconciliation_runs WHERE run_id=?", (str(run_id),)
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["findings"] = json.loads(result.pop("findings_json"))
    result["ledger_mutated"] = False
    result["simulated_only"] = True
    result["live_trading_enabled"] = False
    return result
