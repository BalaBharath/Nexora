import json

import pytest

from apps.api.app.core.database import db_session
from apps.api.app.services.paper_engine_reconciliation import (
    get_paper_engine_reconciliation_run,
    list_paper_engine_reconciliation_runs,
    run_paper_engine_reconciliation,
)


def _quote(minute, bid=1.1000, ask=1.1002):
    stamp = f"2027-01-01T00:{minute:02d}:00+00:00"
    return {
        "bid": bid, "ask": ask, "event_time": stamp, "available_at": stamp,
        "provider_id": "fixture-provider", "source_name": "fixture-provider",
        "broker_label": "fixture-broker", "quote_id": f"reconcile-tick-{minute}",
    }


def _open_position(client, *, portfolio="reconcile-test", key="reconcile-entry-01"):
    response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": "EURUSD", "side": "LONG",
        "quantity_units": 100, "idempotency_key": key,
        "decision_time": "2027-01-01T00:00:00Z", "strategy_id": "reconcile-test",
        "source_name": "fixture-provider", "portfolio_key": portfolio,
    })
    assert response.status_code == 200, response.text
    order = response.json()["order"]
    fill = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100, "idempotency_key": f"{key}-fill", "quote": _quote(1),
    })
    assert fill.status_code == 200, fill.text
    return fill.json()["position"]


def test_empty_ledger_reconciles_as_consistent_and_persists_audit(client):
    report = run_paper_engine_reconciliation()
    assert report["status"] == "CONSISTENT"
    assert report["summary"] == {
        "orders_checked": 0, "positions_checked": 0, "fills_checked": 0,
        "events_checked": 0, "pending_orders": 0, "open_positions": 0,
        "findings_count": 0, "errors_count": 0,
    }
    assert report["ledger_mutated"] is False
    stored = get_paper_engine_reconciliation_run(report["run_id"])
    assert stored["status"] == "CONSISTENT"
    assert stored["findings"] == []


def test_valid_open_position_and_pending_order_are_reported_without_false_alarm(client):
    position = _open_position(client, portfolio="reconcile-valid", key="reconcile-valid-entry")
    pending = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": "GBPUSD", "side": "LONG",
        "quantity_units": 50, "idempotency_key": "reconcile-pending-order",
        "decision_time": "2027-01-01T00:00:00Z", "source_name": "fixture-provider",
        "portfolio_key": "reconcile-pending",
    })
    assert pending.status_code == 200, pending.text
    report = run_paper_engine_reconciliation()
    assert report["status"] == "CONSISTENT"
    assert report["summary"]["orders_checked"] == 2
    assert report["summary"]["positions_checked"] == 1
    assert report["summary"]["fills_checked"] == 1
    assert report["summary"]["pending_orders"] == 1
    assert report["summary"]["open_positions"] == 1
    assert report["findings"] == []
    assert position["status"] == "OPEN"


def test_reconciliation_accepts_partial_and_full_position_exits(client):
    position = _open_position(client, portfolio="reconcile-exits", key="reconcile-exits-entry")
    path = f"/api/paper-engine/positions/{position['position_id']}/close"
    partial = client.post(path, json={
        "quantity_units": 40, "idempotency_key": "reconcile-first-exit",
        "quote": _quote(2, bid=1.1010, ask=1.1012),
    })
    assert partial.status_code == 200, partial.text
    assert partial.json()["position"]["status"] == "PARTIALLY_CLOSED"
    assert partial.json()["position"]["open_quantity_units"] == 60
    final = client.post(path, json={
        "quantity_units": 60, "idempotency_key": "reconcile-final-exit",
        "quote": _quote(3, bid=1.1020, ask=1.1022),
    })
    assert final.status_code == 200, final.text
    assert final.json()["position"]["status"] == "CLOSED"
    report = run_paper_engine_reconciliation()
    assert report["status"] == "CONSISTENT", report["findings"]
    assert report["summary"]["fills_checked"] == 3
    assert report["summary"]["open_positions"] == 0


def test_reconciliation_detects_quantity_corruption_without_repairing_ledger(client):
    position = _open_position(client, portfolio="reconcile-corrupt", key="reconcile-corrupt-entry")
    with db_session() as conn:
        conn.execute(
            "UPDATE paper_engine_positions SET open_quantity_units=77 WHERE position_id=?",
            (position["position_id"],),
        )
    report = run_paper_engine_reconciliation()
    assert report["status"] == "INCONSISTENT"
    finding = next(x for x in report["findings"] if x["code"] == "POSITION_OPEN_QUANTITY_MISMATCH")
    assert finding["entity_id"] == position["position_id"]
    assert finding["expected"] == 100
    assert finding["actual"] == 77
    assert report["ledger_mutated"] is False
    with db_session() as conn:
        row = conn.execute(
            "SELECT open_quantity_units FROM paper_engine_positions WHERE position_id=?",
            (position["position_id"],),
        ).fetchone()
    assert row["open_quantity_units"] == 77


def test_reconciliation_detects_order_fill_total_mismatch(client):
    position = _open_position(client, portfolio="reconcile-order", key="reconcile-order-entry")
    with db_session() as conn:
        conn.execute(
            "UPDATE paper_engine_orders SET filled_quantity=99 WHERE order_id=?",
            (position["order_id"],),
        )
    report = run_paper_engine_reconciliation()
    codes = {x["code"] for x in report["findings"]}
    assert report["status"] == "INCONSISTENT"
    assert "ORDER_FILL_QUANTITY_MISMATCH" in codes


def test_reconciliation_history_is_append_only(client):
    first = run_paper_engine_reconciliation()
    second = run_paper_engine_reconciliation()
    assert first["run_id"] != second["run_id"]
    history = list_paper_engine_reconciliation_runs(limit=10)
    assert history["count"] == 2
    assert history["runs"][0]["run_id"] == second["run_id"]
    with db_session() as conn:
        with pytest.raises(Exception, match="append-only"):
            conn.execute(
                "UPDATE paper_engine_reconciliation_runs SET status='CHANGED' WHERE run_id=?",
                (first["run_id"],),
            )
        with pytest.raises(Exception, match="append-only"):
            conn.execute(
                "DELETE FROM paper_engine_reconciliation_runs WHERE run_id=?",
                (first["run_id"],),
            )


def test_reconciliation_endpoints_expose_report_history_and_missing_run(client):
    response = client.post("/api/paper-engine/reconciliation/run")
    assert response.status_code == 200, response.text
    run_id = response.json()["run_id"]
    history = client.get("/api/paper-engine/reconciliation/runs")
    assert history.status_code == 200
    assert history.json()["count"] == 1
    detail = client.get(f"/api/paper-engine/reconciliation/runs/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["run_id"] == run_id
    missing = client.get("/api/paper-engine/reconciliation/runs/not-a-real-run")
    assert missing.status_code == 404


def test_reconciliation_limit_is_bounded(client):
    assert list_paper_engine_reconciliation_runs(limit=1)["count"] == 0
    with pytest.raises(ValueError, match="between 1 and 200"):
        list_paper_engine_reconciliation_runs(limit=201)


def test_reconciliation_does_not_change_original_trade_ledgers(client):
    _open_position(client, portfolio="reconcile-immutable", key="reconcile-immutable-entry")
    with db_session() as conn:
        before = {}
        for table in ("paper_engine_orders", "paper_engine_positions", "paper_engine_fills", "paper_engine_events"):
            before[table] = [dict(x) for x in conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()]
    report = run_paper_engine_reconciliation()
    with db_session() as conn:
        after = {}
        for table in before:
            after[table] = [dict(x) for x in conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()]
    assert before == after
    assert report["ledger_mutated"] is False
