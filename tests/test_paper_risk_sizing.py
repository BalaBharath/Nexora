import pytest

from apps.api.app.services.paper_risk_sizing import calculate_size_from_prices


def test_usd_quote_pair_sizes_to_risk_budget_in_whole_base_units():
    result = calculate_size_from_prices(
        symbol="EURUSD", side="LONG", entry_price=1.1000, stop_loss_price=1.0950,
        account_equity_usd=10_000, risk_percent=1.0, quote_to_usd_rate=1.0,
    )
    assert result["quantity_units"] == 20_000
    assert result["risk_budget_usd"] == 100
    assert result["estimated_stop_loss_usd"] == pytest.approx(100)
    assert result["stop_distance_pips"] == pytest.approx(50)


def test_short_size_requires_stop_above_entry_and_uses_bid_reference():
    result = calculate_size_from_prices(
        symbol="GBPUSD", side="SHORT", entry_price=1.2700, stop_loss_price=1.2750,
        account_equity_usd=10_000, risk_percent=1.0, quote_to_usd_rate=1.0,
    )
    assert result["quantity_units"] == 20_000
    with pytest.raises(ValueError, match="SHORT"):
        calculate_size_from_prices(
            symbol="GBPUSD", side="SHORT", entry_price=1.2700, stop_loss_price=1.2650,
            account_equity_usd=10_000, risk_percent=1.0, quote_to_usd_rate=1.0,
        )


def test_jpy_quote_currency_uses_usd_conversion_and_jpy_pip_size():
    result = calculate_size_from_prices(
        symbol="USDJPY", side="LONG", entry_price=150.00, stop_loss_price=149.50,
        account_equity_usd=10_000, risk_percent=1.0, quote_to_usd_rate=1 / 150,
    )
    assert result["pip_size"] == 0.01
    assert result["stop_distance_pips"] == pytest.approx(50)
    assert result["quantity_units"] == 29_999
    assert result["estimated_stop_loss_usd"] <= 100


def test_risk_percentage_has_a_hard_two_percent_ceiling():
    with pytest.raises(ValueError, match="risk_percent"):
        calculate_size_from_prices(
            symbol="EURUSD", side="LONG", entry_price=1.1, stop_loss_price=1.09,
            account_equity_usd=10_000, risk_percent=2.01, quote_to_usd_rate=1.0,
        )


def test_zero_distance_and_non_finite_values_are_rejected():
    with pytest.raises(ValueError, match="below"):
        calculate_size_from_prices(
            symbol="EURUSD", side="LONG", entry_price=1.1, stop_loss_price=1.1,
            account_equity_usd=10_000, risk_percent=1.0, quote_to_usd_rate=1.0,
        )
    with pytest.raises(ValueError, match="finite"):
        calculate_size_from_prices(
            symbol="EURUSD", side="LONG", entry_price=float("nan"), stop_loss_price=1.09,
            account_equity_usd=10_000, risk_percent=1.0, quote_to_usd_rate=1.0,
        )


def test_live_sizing_uses_fresh_active_broker_quote_and_concentration_preflight(monkeypatch):
    from contextlib import contextmanager

    from apps.api.app.services import paper_risk_sizing as sizing

    quote = {
        "tick_id": "tick-1", "event_time": "2026-12-31T12:00:00+00:00",
        "age_seconds": 0.5, "bid": 150.00, "ask": 150.02, "mid": 150.01,
        "provider_id": "mt5_broker_terminal", "broker_label": "Demo broker",
    }
    calls = []

    @contextmanager
    def fake_session():
        yield object()

    def fake_quote(_conn, symbol, provider_id, broker_label):
        calls.append((symbol, provider_id, broker_label))
        return quote

    monkeypatch.setattr(sizing, "db_session", fake_session)
    monkeypatch.setattr(sizing, "_active_source", lambda: ("mt5_broker_terminal", "Demo broker"))
    monkeypatch.setattr(sizing, "_fresh_quote", fake_quote)
    monkeypatch.setattr(sizing, "evaluate_paper_entry", lambda **_kwargs: {
        "approved": True, "reasons": ["The proposal passes the concentration checks."],
    })

    result = sizing.calculate_live_paper_size(
        symbol="USDJPY", side="LONG", account_equity_usd=10_000,
        risk_percent=1.0, stop_loss_price=149.52,
    )

    assert result["quantity_units"] > 0
    assert result["position_preflight_approved"] is True
    assert result["quote_source"]["broker_label"] == "Demo broker"
    assert result["conversion_source"]["symbol"] == "USDJPY"
    assert calls == [("USDJPY", "mt5_broker_terminal", "Demo broker")]
