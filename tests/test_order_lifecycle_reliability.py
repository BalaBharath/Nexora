import pytest


def _quote(minute, bid=1.1000, ask=1.1002):
    stamp = f"2027-01-01T00:{minute:02d}:00+00:00"
    return {
        "bid": bid, "ask": ask, "event_time": stamp, "available_at": stamp,
        "provider_id": "fixture-provider", "source_name": "fixture-provider",
        "broker_label": "fixture-broker", "quote_id": f"tick-{minute}",
    }


def _open_position(client, *, symbol="EURUSD", portfolio="lifecycle-test", key="lifecycle-entry-01"):
    response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": symbol, "side": "LONG",
        "quantity_units": 100, "idempotency_key": key,
        "decision_time": "2027-01-01T00:00:00Z", "strategy_id": "reliability-test",
        "decision_id": f"decision-{key}", "source_name": "fixture-provider",
        "portfolio_key": portfolio,
    })
    assert response.status_code == 200, response.text
    order = response.json()["order"]
    filled = client.post(f"/api/paper-engine/orders/{order['order_id']}/fills", json={
        "quantity_units": 100, "idempotency_key": f"{key}-fill", "quote": _quote(1),
    })
    assert filled.status_code == 200, filled.text
    return filled.json()["position"]


def test_fill_idempotency_replays_same_request_and_rejects_changed_quantity(client):
    response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": "EURUSD", "side": "LONG",
        "quantity_units": 100, "idempotency_key": "fill-idempotency-order",
        "decision_time": "2027-01-01T00:00:00Z", "source_name": "fixture-provider",
        "portfolio_key": "fill-idempotency-test",
    })
    assert response.status_code == 200, response.text
    order_id = response.json()["order"]["order_id"]
    request = {"quantity_units": 40, "idempotency_key": "fill-idempotency-key", "quote": _quote(1)}
    first = client.post(f"/api/paper-engine/orders/{order_id}/fills", json=request)
    replay = client.post(f"/api/paper-engine/orders/{order_id}/fills", json=request)
    assert first.status_code == replay.status_code == 200
    assert replay.json()["replayed"] is True
    assert replay.json()["fill"]["fill_id"] == first.json()["fill"]["fill_id"]

    changed = {**request, "quantity_units": 41}
    rejected = client.post(f"/api/paper-engine/orders/{order_id}/fills", json=changed)
    assert rejected.status_code == 400
    assert "different request parameters" in rejected.json()["detail"]


def test_exit_orders_reserve_remaining_position_quantity(client):
    from apps.api.app.services.unified_paper import submit_paper_order

    position = _open_position(client, portfolio="exit-reservation-test", key="exit-reserve-entry")
    common = {
        "mode": "HISTORICAL_PAPER", "symbol": "EURUSD", "side": "SHORT",
        "decision_time": "2027-01-01T00:02:00Z", "purpose": "EXIT",
        "position_id": position["position_id"], "source_name": "fixture-provider",
        "portfolio_key": "exit-reservation-test",
    }
    first = submit_paper_order(**common, quantity_units=70, idempotency_key="exit-reserve-order-1")
    assert first["order"]["status"] == "ACCEPTED"

    with pytest.raises(ValueError, match="unreserved open quantity"):
        submit_paper_order(**common, quantity_units=31, idempotency_key="exit-reserve-order-2")

    second = submit_paper_order(**common, quantity_units=30, idempotency_key="exit-reserve-order-3")
    assert second["order"]["status"] == "ACCEPTED"


def test_cancel_is_safe_to_retry_and_blocks_later_fills(client):
    order_response = client.post("/api/paper-engine/orders", json={
        "mode": "HISTORICAL_PAPER", "symbol": "EURUSD", "side": "LONG",
        "quantity_units": 100, "idempotency_key": "cancel-retry-order",
        "decision_time": "2027-01-01T00:00:00Z", "source_name": "fixture-provider",
        "portfolio_key": "cancel-retry-test",
    })
    assert order_response.status_code == 200, order_response.text
    order_id = order_response.json()["order"]["order_id"]
    partial = client.post(f"/api/paper-engine/orders/{order_id}/fills", json={
        "quantity_units": 20, "idempotency_key": "cancel-retry-partial", "quote": _quote(1),
    })
    assert partial.status_code == 200, partial.text

    path = f"/api/paper-engine/orders/{order_id}/cancel"
    first = client.post(path, json={"reason": "operator cancel"})
    replay = client.post(path, json={"reason": "operator cancel"})
    assert first.status_code == replay.status_code == 200
    assert replay.json()["replayed"] is True
    assert replay.json()["order"]["filled_quantity"] == 20

    later = client.post(f"/api/paper-engine/orders/{order_id}/fills", json={
        "quantity_units": 10, "idempotency_key": "cancel-retry-later", "quote": _quote(2),
    })
    assert later.status_code == 400
    assert "CANCELLED" in later.json()["detail"]


def test_close_request_replays_after_position_is_closed(client):
    position = _open_position(client, portfolio="close-replay-test", key="close-replay-entry")
    path = f"/api/paper-engine/positions/{position['position_id']}/close"
    request = {"idempotency_key": "close-replay-key", "quote": _quote(2, bid=1.1010, ask=1.1012)}
    first = client.post(path, json=request)
    assert first.status_code == 200, first.text
    assert first.json()["position"]["status"] == "CLOSED"

    replay = client.post(path, json=request)
    assert replay.status_code == 200, replay.text
    assert replay.json()["replayed"] is True
    assert replay.json()["fill"]["fill_id"] == first.json()["fill"]["fill_id"]
    assert replay.json()["position"]["status"] == "CLOSED"


def test_close_idempotency_keys_do_not_collide_after_a_long_shared_prefix(client):
    first_position = _open_position(
        client, symbol="EURUSD", portfolio="close-key-eurusd", key="close-key-entry-eurusd"
    )
    second_position = _open_position(
        client, symbol="GBPUSD", portfolio="close-key-gbpusd", key="close-key-entry-gbpusd"
    )
    shared = "x" * 110
    key_a, key_b = shared + "AAAAAAA1", shared + "BBBBBBB2"
    close_a = client.post(
        f"/api/paper-engine/positions/{first_position['position_id']}/close",
        json={"idempotency_key": key_a, "quote": _quote(2, bid=1.1010, ask=1.1012)},
    )
    close_b = client.post(
        f"/api/paper-engine/positions/{second_position['position_id']}/close",
        json={"idempotency_key": key_b, "quote": _quote(2, bid=1.2510, ask=1.2512)},
    )
    assert close_a.status_code == close_b.status_code == 200
    assert close_a.json()["order"]["order_id"] != close_b.json()["order"]["order_id"]


def test_close_replay_supports_pre_58_derived_keys(client):
    from apps.api.app.services.unified_paper import fill_paper_order, submit_paper_order

    position = _open_position(client, portfolio="legacy-close-replay", key="legacy-close-entry")
    caller_key = "legacy-close-idempotency-key"
    old_order_key = caller_key[:110] + ":order"
    old_fill_key = caller_key[:110] + ":fill"
    old_order = submit_paper_order(
        mode="HISTORICAL_PAPER", symbol="EURUSD", side="SHORT", quantity_units=100,
        idempotency_key=old_order_key, decision_time="2027-01-01T00:02:00Z",
        strategy_id="reliability-test", purpose="EXIT", position_id=position["position_id"],
        source_name="fixture-provider", portfolio_key="legacy-close-replay",
        commission_bps_per_side=2, slippage_bps_per_side=0.5,
    )
    original = fill_paper_order(
        order_id=old_order["order"]["order_id"], quantity_units=100,
        idempotency_key=old_fill_key, quote=_quote(2, bid=1.1010, ask=1.1012),
    )
    replay = client.post(
        f"/api/paper-engine/positions/{position['position_id']}/close",
        json={"idempotency_key": caller_key, "quote": _quote(2, bid=1.1010, ask=1.1012)},
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["replayed"] is True
    assert replay.json()["fill"]["fill_id"] == original["fill"]["fill_id"]


def test_live_order_submit_retry_replays_without_requiring_connected_source(client, monkeypatch):
    from apps.api.app.services import unified_paper, portfolio_risk

    now = "2027-01-01T00:01:00+00:00"
    monkeypatch.setattr(unified_paper, "_live_source", lambda: ("fixture-provider", "fixture-broker"))
    monkeypatch.setattr(unified_paper, "_live_quote", lambda conn, symbol, source: {
        "bid": 1.1000, "ask": 1.1002, "event_time": now, "available_at": now,
        "provider_id": source[0], "broker_label": source[1], "source_name": source[0],
        "quote_id": "live-retry-tick", "quote_age_seconds": 0.1,
    })
    monkeypatch.setattr(portfolio_risk, "evaluate_paper_entry", lambda **kwargs: {
        "approved": True, "reasons": [], "live_trading_enabled": False,
    })
    request = {
        "mode": "LIVE_PAPER", "symbol": "EURUSD", "side": "LONG", "quantity_units": 100,
        "idempotency_key": "live-submit-retry-key", "decision_time": "2027-01-01T00:00:00Z",
        "strategy_id": "reliability-test", "source_name": "fixture-provider",
        "portfolio_key": "live-submit-retry-test",
    }
    first = unified_paper.submit_paper_order(**request)
    assert first["order"]["status"] == "ACCEPTED"

    def disconnected():
        raise RuntimeError("fixture adapter disconnected")

    monkeypatch.setattr(unified_paper, "_live_source", disconnected)
    replay = unified_paper.submit_paper_order(**request)
    assert replay["replayed"] is True
    assert replay["order"]["order_id"] == first["order"]["order_id"]


def test_new_close_key_does_not_attach_to_legacy_truncated_key_for_another_position(client):
    from apps.api.app.services.unified_paper import submit_paper_order

    position_a = _open_position(
        client, symbol="EURUSD", portfolio="legacy-collision-a", key="legacy-collision-entry-a"
    )
    position_b = _open_position(
        client, symbol="GBPUSD", portfolio="legacy-collision-b", key="legacy-collision-entry-b"
    )
    shared = "z" * 110
    old_key, new_key = shared + "AAAAAAA1", shared + "BBBBBBB2"
    # Simulate a pending pre-5.8 close order that used the old truncated key.
    legacy_order = submit_paper_order(
        mode="HISTORICAL_PAPER", symbol="EURUSD", side="SHORT", quantity_units=100,
        idempotency_key=old_key[:110] + ":order", decision_time="2027-01-01T00:02:00Z",
        strategy_id="reliability-test", purpose="EXIT", position_id=position_a["position_id"],
        source_name="fixture-provider", portfolio_key="legacy-collision-a",
    )
    assert legacy_order["order"]["status"] == "ACCEPTED"

    new_close = client.post(
        f"/api/paper-engine/positions/{position_b['position_id']}/close",
        json={"idempotency_key": new_key, "quote": _quote(2, bid=1.2510, ask=1.2512)},
    )
    assert new_close.status_code == 200, new_close.text
    assert new_close.json()["position"]["status"] == "CLOSED"
    assert new_close.json()["order"]["order_id"] != legacy_order["order"]["order_id"]
