import pytest

from apps.api.app.services.paper_currency_exposure import calculate_currency_exposure_units


def test_long_eurusd_creates_long_eur_short_usd_legs():
    positions = [{"symbol": "EURUSD", "side": "LONG", "quantity_units": 10_000}]
    result = calculate_currency_exposure_units(positions=positions, mid_by_symbol={"EURUSD": 1.10})
    assert result["EUR"] == pytest.approx(10_000)
    assert result["USD"] == pytest.approx(-11_000)


def test_short_gbpusd_reverses_currency_legs():
    positions = [{"symbol": "GBPUSD", "side": "SHORT", "quantity_units": 5_000}]
    result = calculate_currency_exposure_units(positions=positions, mid_by_symbol={"GBPUSD": 1.25})
    assert result["GBP"] == pytest.approx(-5_000)
    assert result["USD"] == pytest.approx(6_250)


def test_opposite_positions_net_currency_exposure():
    positions = [
        {"symbol": "EURUSD", "side": "LONG", "quantity_units": 10_000},
        {"symbol": "EURUSD", "side": "SHORT", "quantity_units": 4_000},
    ]
    result = calculate_currency_exposure_units(positions=positions, mid_by_symbol={"EURUSD": 1.10})
    assert result["EUR"] == pytest.approx(6_000)
    assert result["USD"] == pytest.approx(-6_600)


def test_missing_or_invalid_mark_fails_instead_of_guessing():
    position = [{"symbol": "USDJPY", "side": "LONG", "quantity_units": 1000}]
    with pytest.raises(ValueError, match="Missing"):
        calculate_currency_exposure_units(positions=position, mid_by_symbol={})
    with pytest.raises(ValueError, match="Invalid"):
        calculate_currency_exposure_units(positions=position, mid_by_symbol={"USDJPY": float("nan")})
