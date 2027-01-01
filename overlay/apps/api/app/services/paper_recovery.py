"""Read-only reconciliation checks for the simulated automation ledger."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from ..core.database import db_session
from .automation_store import ensure_automation_schema, list_paper_attempts, record_automation_event
from .live_paper import _ensure_schema, _current_source
from .paper_protection import ensure_protection_schema
from .paper_protection_monitor import paper_protection_monitor



def recovery_status_for_issues(issues: list[dict[str, Any]]) -> str:
    return "REVIEW_REQUIRED" if issues else "CONSISTENT"


def reconcile_paper_automation() -> dict[str, Any]:
    ensure_automation_schema()
    _ensure_schema()
    ensure_protection_schema()
    attempts = list_paper_attempts(500)
    source = _current_source()
    issues: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    with db_session() as conn:
        for attempt in attempts:
            status = str(attempt.get("status") or "")
            position_id = attempt.get("position_id")
            position = None
            if position_id:
                position = conn.execute(
                    "SELECT position_id,status,provider_id,broker_label,symbol FROM live_paper_positions WHERE position_id=?",
                    (position_id,),
                ).fetchone()
            if status == "CLAIMED":
                updated = datetime.fromisoformat(str(attempt["updated_at"]).replace("Z", "+00:00"))
                if updated.tzinfo is None:
                    updated = updated.replace(tzinfo=timezone.utc)
                if now - updated.astimezone(timezone.utc) > timedelta(minutes=2):
                    issues.append({"severity": "HIGH", "code": "STALE_CLAIM", "attempt_id": attempt["attempt_id"],
                                   "reason": "Candidate attempt remains CLAIMED without a completed decision."})
            if status == "ORDER_RESULT_INCOMPLETE" and position is None and attempt.get("order_id"):
                issues.append({"severity": "CRITICAL", "code": "ORDER_WITHOUT_POSITION_REFERENCE",
                               "attempt_id": attempt["attempt_id"],
                               "reason": "Automation recorded an order identifier without a matching position identifier; manual ledger review is required."})
            if status in {"FILLED_PROTECTED", "CRITICAL_UNPROTECTED_POSITION"}:
                if position is None:
                    issues.append({"severity": "CRITICAL", "code": "FILLED_POSITION_MISSING",
                                   "attempt_id": attempt["attempt_id"], "reason": "Automation ledger says filled but the paper position is missing."})
                elif position["status"] == "OPEN":
                    protection = conn.execute(
                        "SELECT status FROM live_paper_protection WHERE position_id=?", (position_id,)
                    ).fetchone()
                    if protection is None or protection["status"] != "ACTIVE":
                        issues.append({"severity": "CRITICAL", "code": "ACTIVE_PROTECTION_MISSING",
                                       "attempt_id": attempt["attempt_id"], "position_id": position_id,
                                       "reason": "Automated open paper position has no ACTIVE local protective level."})
                    if source and (str(position["provider_id"]), str(position["broker_label"])) != source:
                        issues.append({"severity": "HIGH", "code": "ACTIVE_SOURCE_MISMATCH",
                                       "attempt_id": attempt["attempt_id"], "position_id": position_id,
                                       "reason": "Open automated position belongs to a different broker/provider than the currently connected source."})
        monitor = paper_protection_monitor.status()
        if monitor.get("state") == "PAUSED_ERROR":
            issues.append({"severity": "CRITICAL", "code": "PROTECTION_MONITOR_PAUSED_ERROR",
                           "reason": monitor.get("last_error") or "Protection monitor needs manual review."})
    result = {
        "status": recovery_status_for_issues(issues),
        "issue_count": len(issues),
        "issues": issues,
        "attempts_checked": len(attempts),
        "active_source": {"provider_id": source[0], "broker_label": source[1]} if source else None,
        "protection_monitor": monitor,
        "automatic_repairs_performed": False,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "limitations": [
            "Reconciliation is read-only; it never edits or closes a paper position.",
            "It checks only the local paper ledger and local protection records, not broker execution state.",
            "The worker and monitor are process-local and require one local API worker.",
        ],
        "live_trading_enabled": False,
    }
    record_automation_event("PAPER_LEDGER_RECONCILIATION", result["status"],
                            reason=f"{len(issues)} issue(s)" if issues else "No local ledger inconsistencies detected.",
                            payload={"issue_count": len(issues), "issues": issues[:25]})
    return result
