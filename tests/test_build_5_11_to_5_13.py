"""Combined Builds 5.11-5.13: system lifecycle, failure paths and release audit."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from apps.api.app.core.database import db_session


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _quote(event_time: datetime, *, bid: float = 1.1000, ask: float = 1.1002,
           provider: str = "fixture-provider", source: str = "fixture-provider") -> dict:
    stamp = _stamp(event_time)
    return {
        "bid": bid,
        "ask": ask,
        "event_time": stamp,
        "available_at": stamp,
        "provider_id": provider,
        "source_name": source,
        "broker_label": "fixture-broker",
        "quote_id": "build-511-to-513-fixture-quote",
    }


def _historical_order(client, *, key: str, portfolio: str,
                      symbol: str = "EURUSD", quantity: float = 100,
                      decision_time: str = "2027-01-01T00:00:00+00:00") -> dict:
    response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER",
        "symbol": symbol,
        "side": "LONG",
        "quantity_units": quantity,
        "idempotency_key": key,
        "decision_time": decision_time,
        "strategy_id": "build-5.11-to-5.13-test",
        "decision_id": f"decision-{key}",
        "source_name": "fixture-provider",
        "portfolio_key": portfolio,
        "commission_bps_per_side": 2,
        "slippage_bps_per_side": 0.5,
    })
    assert response.status_code == 200, response.text
    return response.json()["order"]


def _strategy_bars(count: int, decision_time: datetime) -> list[dict]:
    first = decision_time - timedelta(minutes=count)
    price = 1.2
    bars = []
    for index in range(count):
        price -= 0.001
        stamp = _stamp(first + timedelta(minutes=index))
        bars.append({
            "bar_id": f"build-511-fixture-{index}",
            "timestamp": stamp,
            "available_at": stamp,
            "open": price + 0.0002,
            "high": price + 0.0003,
            "low": price - 0.0003,
            "close": price,
            "quality": "VALID",
            "source": "isolated-build-511-fixture",
        })
    return bars


def _snapshot_trade_ledgers() -> dict[str, list[dict]]:
    tables = (
        "paper_engine_orders",
        "paper_engine_positions",
        "paper_engine_fills",
        "paper_engine_events",
    )
    with db_session() as conn:
        return {
            table: [dict(row) for row in conn.execute(
                f"SELECT * FROM {table} ORDER BY rowid"
            ).fetchall()]
            for table in tables
        }


# ---------------------------------------------------------------------------
# Build 5.11 — strategy decision through a complete simulated trade lifecycle
# ---------------------------------------------------------------------------

def test_511_strategy_risk_paper_execution_exit_and_reconciliation(client):
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    decision_time = now - timedelta(minutes=10)
    bars = _strategy_bars(60, decision_time)

    evaluation = client.post("/api/algorithm-engine/evaluate", json={
        "strategy_id": "rsi_reversion",
        "symbol": "EURUSD",
        "timeframe": "1m",
        "decision_time": _stamp(decision_time),
        "bars": bars,
        "cost_model": {
            "spread_bps": 1,
            "commission_bps_per_side": 2,
            "slippage_bps_per_side": 0.5,
        },
    })
    assert evaluation.status_code == 200, evaluation.text
    decision = evaluation.json()
    assert decision["decision"] == "LONG"
    assert decision["execution"] == "NOT_SUBMITTED"
    assert decision["risk_review_required"] is True
    assert decision["decision_id"]
    assert decision["bar_snapshot_sha256"]

    # Strategy evaluation must not silently create an order or position.
    before = client.get("/api/paper-engine/state").json()
    assert before["orders"] == []
    assert before["positions"] == []
    assert before["fills"] == []

    portfolio = "build-511-complete-cycle"
    risk = client.get("/api/paper-engine/risk", params={
        "mode": "HISTORICAL_PAPER", "portfolio_key": portfolio,
    })
    assert risk.status_code == 200, risk.text
    assert risk.json()["counted_exposure_slots"] == 0
    assert risk.json()["live_trading_enabled"] is False

    submitted = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER",
        "symbol": decision["symbol"],
        "side": decision["decision"],
        "quantity_units": 100,
        "idempotency_key": "build-511-entry-order-001",
        "decision_time": decision["decision_time"],
        "strategy_id": decision["strategy_id"],
        "decision_id": decision["decision_id"],
        "source_name": "fixture-provider",
        "portfolio_key": portfolio,
        "commission_bps_per_side": 2,
        "slippage_bps_per_side": 0.5,
        "stop_loss_price": decision["stop_loss_price"],
        "take_profit_price": decision["take_profit_price"],
    })
    assert submitted.status_code == 200, submitted.text
    order = submitted.json()["order"]
    assert order["status"] == "ACCEPTED"
    assert order["decision_id"] == decision["decision_id"]
    assert submitted.json()["simulated_only"] is True

    entry_quote = _quote(
        decision_time + timedelta(minutes=1), bid=decision["reference_price"],
        ask=decision["reference_price"] + 0.0002,
    )
    filled = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100,
        "idempotency_key": "build-511-entry-fill-001",
        "quote": entry_quote,
    })
    assert filled.status_code == 200, filled.text
    position = filled.json()["position"]
    assert filled.json()["order"]["status"] == "FILLED"
    assert position["status"] == "OPEN"
    assert position["open_quantity_units"] == 100
    position_id = position["position_id"]

    protected = client.post(f"/api/paper-engine/positions/{position_id}/protect", json={
        "stop_loss_price": decision["stop_loss_price"],
        "take_profit_price": decision["take_profit_price"],
    })
    assert protected.status_code == 200, protected.text
    assert protected.json()["position"]["status"] == "PROTECTED"

    exit_quote = _quote(
        datetime.now(timezone.utc) + timedelta(minutes=2),
        bid=decision["reference_price"] + 0.0100,
        ask=decision["reference_price"] + 0.0102,
    )
    closed = client.post(f"/api/paper-engine/positions/{position_id}/close", json={
        "idempotency_key": "build-511-exit-close-001",
        "quote": exit_quote,
    })
    assert closed.status_code == 200, closed.text
    final_position = closed.json()["position"]
    assert final_position["status"] == "CLOSED"
    assert final_position["open_quantity_units"] == 0
    assert final_position["realized_gross_pnl"] > 0
    assert closed.json()["simulated_only"] is True
    assert closed.json()["live_trading_enabled"] is False

    state = client.get("/api/paper-engine/state")
    assert state.status_code == 200
    ledger = state.json()
    assert len(ledger["fills"]) == 2
    assert {item["purpose"] for item in ledger["orders"]} == {"ENTRY", "EXIT"}
    event_types = {item["event_type"] for item in ledger["events"]}
    assert {"SUBMITTED", "ACCEPTED", "FILLED", "PROTECTED", "CLOSED"}.issubset(event_types)
    assert ledger["simulated_only"] is True
    assert ledger["live_trading_enabled"] is False

    audit = client.post("/api/paper-engine/reconciliation/run")
    assert audit.status_code == 200, audit.text
    assert audit.json()["status"] == "CONSISTENT", audit.json()["findings"]
    assert audit.json()["summary"]["orders_checked"] == 2
    assert audit.json()["summary"]["fills_checked"] == 2
    assert audit.json()["ledger_mutated"] is False


# ---------------------------------------------------------------------------
# Build 5.12 — disconnection, provenance, time and quantity failure paths
# ---------------------------------------------------------------------------

def test_512_live_paper_disconnect_rejects_entry_and_fill(client, monkeypatch):
    from apps.api.app.services import unified_paper

    monkeypatch.setattr(unified_paper, "_live_source", lambda: None)
    response = client.post("/api/paper-engine/orders", json={
        "mode": "LIVE_PAPER",
        "symbol": "EURUSD",
        "side": "LONG",
        "quantity_units": 100,
        "idempotency_key": "build-512-live-disconnect",
        "decision_time": "2027-01-01T00:00:00+00:00",
        "portfolio_key": "build-512-live-disconnect",
    })
    assert response.status_code == 200, response.text
    order = response.json()["order"]
    assert order["status"] == "REJECTED"
    assert "disconnected" in order["rejection_reason"].lower()
    assert response.json()["live_trading_enabled"] is False

    fill = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100,
        "idempotency_key": "build-512-live-disconnect-fill",
    })
    assert fill.status_code == 400
    assert "REJECTED" in fill.json()["detail"]
    state = client.get("/api/paper-engine/state").json()
    assert state["fills"] == []
    assert state["positions"] == []


def test_512_historical_fill_rejects_wrong_provider_and_predecision_quote(client):
    order = _historical_order(
        client, key="build-512-provenance-order", portfolio="build-512-provenance",
        decision_time="2027-01-01T01:00:00+00:00",
    )
    wrong_source = _quote(
        datetime(2027, 1, 1, 1, 1, tzinfo=timezone.utc),
        provider="unapproved-provider", source="unapproved-provider",
    )
    rejected_source = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100,
        "idempotency_key": "build-512-wrong-source-fill",
        "quote": wrong_source,
    })
    assert rejected_source.status_code == 400
    assert "source" in rejected_source.json()["detail"].lower()

    early_quote = _quote(
        datetime(2027, 1, 1, 0, 59, tzinfo=timezone.utc),
    )
    rejected_time = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100,
        "idempotency_key": "build-512-predecision-fill",
        "quote": early_quote,
    })
    assert rejected_time.status_code == 400
    assert "Future-data leakage blocked" in rejected_time.json()["detail"]

    state = client.get("/api/paper-engine/state").json()
    assert state["fills"] == []
    assert state["positions"] == []
    persisted = next(item for item in state["orders"] if item["order_id"] == order["order_id"])
    assert persisted["status"] == "ACCEPTED"


def test_512_partial_fill_overfill_and_cancel_fail_closed(client):
    order = _historical_order(
        client, key="build-512-partial-order", portfolio="build-512-partial",
        decision_time="2027-01-01T00:00:00+00:00", quantity=100,
    )
    first = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 40,
        "idempotency_key": "build-512-partial-fill-001",
        "quote": _quote(datetime(2027, 1, 1, 0, 1, tzinfo=timezone.utc)),
    })
    assert first.status_code == 200, first.text
    assert first.json()["order"]["status"] == "PARTIALLY_FILLED"

    overfill = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 61,
        "idempotency_key": "build-512-overfill-attempt",
        "quote": _quote(datetime(2027, 1, 1, 0, 2, tzinfo=timezone.utc)),
    })
    assert overfill.status_code == 400

    cancelled = client.post(f"/api/paper-engine/orders/{order['order_id']}/cancel", json={
        "reason": "combined-build regression test",
    })
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["order"]["status"] == "CANCELLED"
    assert cancelled.json()["order"]["filled_quantity"] == 40

    late_fill = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 60,
        "idempotency_key": "build-512-fill-after-cancel",
        "quote": _quote(datetime(2027, 1, 1, 0, 3, tzinfo=timezone.utc)),
    })
    assert late_fill.status_code == 400
    assert "CANCELLED" in late_fill.json()["detail"]

    state = client.get("/api/paper-engine/state").json()
    stored_order = next(item for item in state["orders"] if item["order_id"] == order["order_id"])
    assert stored_order["status"] == "CANCELLED"
    assert stored_order["filled_quantity"] == 40
    assert len([item for item in state["fills"] if item["order_id"] == order["order_id"]]) == 1


# ---------------------------------------------------------------------------
# Build 5.13 — release/API safety contract and immutable audit verification
# ---------------------------------------------------------------------------

def test_513_reconciliation_is_read_only_for_all_authoritative_trade_ledgers(client):
    order = _historical_order(
        client, key="build-513-audit-order", portfolio="build-513-audit",
        decision_time="2027-01-01T00:00:00+00:00",
    )
    fill = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100,
        "idempotency_key": "build-513-audit-fill",
        "quote": _quote(datetime(2027, 1, 1, 0, 1, tzinfo=timezone.utc)),
    })
    assert fill.status_code == 200, fill.text

    before = _snapshot_trade_ledgers()
    first = client.post("/api/paper-engine/reconciliation/run")
    assert first.status_code == 200, first.text
    report = first.json()
    assert report["status"] == "CONSISTENT", report["findings"]
    assert report["ledger_mutated"] is False
    assert report["live_trading_enabled"] is False
    after = _snapshot_trade_ledgers()
    assert before == after

    second = client.post("/api/paper-engine/reconciliation/run")
    assert second.status_code == 200, second.text
    assert second.json()["run_id"] != report["run_id"]
    history = client.get("/api/paper-engine/reconciliation/runs?limit=10")
    assert history.status_code == 200
    assert history.json()["count"] == 2
    detail = client.get(f"/api/paper-engine/reconciliation/runs/{report['run_id']}")
    assert detail.status_code == 200
    assert detail.json()["snapshot_sha256"] == report["snapshot_sha256"]


def test_513_release_api_contract_keeps_real_execution_unavailable(client):
    root = client.get("/")
    assert root.status_code == 200
    release = root.json()["release"]
    assert release == client.get("/openapi.json").json()["info"]["version"]
    assert tuple(int(part) for part in release.split(".")) >= (5, 13, 0)
    assert root.json()["live_trading_enabled"] is False

    paths = set(client.get("/openapi.json").json()["paths"])
    required = {
        "/api/algorithm-engine/evaluate",
        "/api/paper-engine/orders",
        "/api/paper-engine/orders/{order_id}/fills",
        "/api/paper-engine/positions/{position_id}/close",
        "/api/paper-engine/risk",
        "/api/paper-engine/reconciliation/run",
        "/api/paper-engine/reconciliation/runs",
    }
    assert required.issubset(paths)

    real_order = client.post("/api/paper-engine/orders", json={
        "mode": "LIVE_REAL",
        "symbol": "EURUSD",
        "side": "LONG",
        "quantity_units": 100,
        "idempotency_key": "build-513-real-route-denied",
        "decision_time": "2027-01-01T00:00:00+00:00",
    })
    assert real_order.status_code == 422
    state = client.get("/api/paper-engine/state").json()
    assert state["orders"] == []
    assert state["fills"] == []
    assert state["positions"] == []
    assert state["live_trading_enabled"] is False
