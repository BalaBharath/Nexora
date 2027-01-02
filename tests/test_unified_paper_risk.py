from apps.api.app.services.unified_paper_risk import combine_live_position_rows


def _position(position_id, provider="mt5", broker="demo", quantity=1000):
    return {
        "position_id": position_id,
        "symbol": "EURUSD",
        "side": "LONG",
        "quantity_units": quantity,
        "provider_id": provider,
        "broker_label": broker,
    }


def test_exposure_normalization_combines_legacy_and_unified_ledgers():
    positions, errors = combine_live_position_rows(
        legacy_positions=[_position("legacy-1")],
        unified_positions=[_position("unified-1", quantity=2500)],
        source=("mt5", "demo"),
    )
    assert errors == []
    assert len(positions) == 2
    assert {item["ledger"] for item in positions} == {
        "LEGACY_LIVE_PAPER", "UNIFIED_PAPER_ENGINE",
    }
    assert {item["quantity_units"] for item in positions} == {1000.0, 2500.0}


def test_exposure_normalization_fails_closed_on_mixed_broker_source():
    positions, errors = combine_live_position_rows(
        legacy_positions=[_position("legacy-1")],
        unified_positions=[_position("unified-1", provider="other-provider")],
        source=("mt5", "demo"),
    )
    assert len(positions) == 1
    assert len(errors) == 1
    assert "not the connected source" in errors[0]


def test_exposure_normalization_rejects_invalid_remaining_quantity():
    bad = _position("unified-bad", quantity=0)
    positions, errors = combine_live_position_rows(
        legacy_positions=[], unified_positions=[bad], source=("mt5", "demo"),
    )
    assert positions == []
    assert "invalid symbol, side, or open quantity" in errors[0]


def test_partial_entry_cannot_resume_filling_after_position_reduction(client, monkeypatch):
    from datetime import datetime, timezone

    import pytest
    from apps.api.app.services import portfolio_risk, unified_paper

    stamp = datetime.now(timezone.utc).isoformat()
    source = ("fixture-provider", "fixture-broker")
    monkeypatch.setattr(unified_paper, "_live_source", lambda: source)
    monkeypatch.setattr(unified_paper, "_live_quote", lambda _conn, symbol, active_source: {
        "bid": 1.09,
        "ask": 1.0902,
        "event_time": stamp,
        "available_at": stamp,
        "provider_id": active_source[0],
        "broker_label": active_source[1],
        "source_name": active_source[0],
        "quote_id": f"{symbol}-fixture-tick",
        "quote_age_seconds": 0.2,
    })
    monkeypatch.setattr(portfolio_risk, "evaluate_paper_entry", lambda **_kwargs: {
        "approved": True, "reasons": [], "live_trading_enabled": False,
    })

    order = unified_paper.submit_paper_order(
        mode="LIVE_PAPER", symbol="EURUSD", side="LONG", quantity_units=1000,
        idempotency_key="partial-entry-0001", decision_time=stamp,
        strategy_id="fixture-strategy", portfolio_key="partial-entry-book",
    )["order"]
    first_fill = unified_paper.fill_paper_order(
        order_id=order["order_id"], quantity_units=500,
        idempotency_key="partial-entry-fill-01",
    )
    position_id = first_fill["position"]["position_id"]

    exit_order = unified_paper.submit_paper_order(
        mode="LIVE_PAPER", symbol="EURUSD", side="SHORT", quantity_units=100,
        idempotency_key="partial-exit-0001", decision_time=stamp,
        purpose="EXIT", position_id=position_id,
        portfolio_key="partial-entry-book",
    )["order"]
    unified_paper.fill_paper_order(
        order_id=exit_order["order_id"], quantity_units=100,
        idempotency_key="partial-exit-fill-01",
    )

    with pytest.raises(ValueError, match="after its position has been reduced"):
        unified_paper.fill_paper_order(
            order_id=order["order_id"], quantity_units=500,
            idempotency_key="partial-entry-fill-02",
        )
