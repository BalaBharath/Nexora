import pytest

from apps.api.app.services.contract_margin import calculate_contract_margin


def args(**overrides):
    value = dict(symbol="EURUSD", lots=0.127, contract_size_units=100000,
                 minimum_lots=0.01, lot_step=0.01, leverage=100,
                 reference_price=1.10, quote_to_usd_rate=1.0,
                 account_equity_usd=10000, existing_margin_used_usd=100,
                 max_margin_usage_pct=50)
    value.update(overrides)
    return value


def test_volume_is_rounded_down_to_step():
    result = calculate_contract_margin(**args())
    assert result["normalized_lots"] == pytest.approx(0.12)
    assert result["quantity_units"] == pytest.approx(12000)
    assert result["required_margin_usd_estimate"] == pytest.approx(132)


def test_insufficient_margin_is_rejected():
    result = calculate_contract_margin(**args(account_equity_usd=100, existing_margin_used_usd=0))
    assert result["approved"] is False
    assert any("Insufficient" in reason for reason in result["reasons"])


def test_below_minimum_after_rounding_is_rejected():
    result = calculate_contract_margin(**args(lots=0.019))
    assert result["normalized_lots"] == pytest.approx(0.01)
    assert result["approved"] is True
    result = calculate_contract_margin(**args(lots=0.009))
    assert result["normalized_lots"] == 0
    assert result["approved"] is False


def test_invalid_non_finite_input_rejected():
    with pytest.raises(ValueError):
        calculate_contract_margin(**args(reference_price=float("nan")))


def test_no_order_or_account_read_claims():
    result = calculate_contract_margin(**args())
    assert result["creates_order"] is False
    assert result["reads_broker_account"] is False
    assert result["live_trading_enabled"] is False


def test_minimum_lot_and_step_must_be_compatible():
    with pytest.raises(ValueError, match="multiple of lot_step"):
        calculate_contract_margin(**args(minimum_lots=0.015, lot_step=0.01))
    with pytest.raises(ValueError, match="cannot be smaller"):
        calculate_contract_margin(**args(minimum_lots=0.001, lot_step=0.01))
    with pytest.raises(ValueError, match="at least 0.000001"):
        calculate_contract_margin(**args(lot_step=0.0000001))


def test_derived_overflow_is_rejected():
    with pytest.raises(ValueError, match="out-of-range"):
        calculate_contract_margin(**args(contract_size_units=1e308, reference_price=1e308))


def test_service_caps_requested_lots():
    with pytest.raises(ValueError, match="must not exceed 1000"):
        calculate_contract_margin(**args(lots=1001))
