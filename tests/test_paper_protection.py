import pytest

from apps.api.app.services.paper_protection import protection_trigger


def test_long_stop_uses_bid_side():
    result = protection_trigger(side="LONG", bid=1.0949, ask=1.0950,
                                stop_loss_price=1.0950, take_profit_price=1.1100)
    assert result["triggered"] is True
    assert result["reason"] == "STOP_LOSS"
    assert result["price_side"] == "BID"


def test_long_target_uses_bid_and_does_not_trigger_on_ask_only():
    result = protection_trigger(side="LONG", bid=1.1100, ask=1.1101,
                                stop_loss_price=1.0900, take_profit_price=1.1100)
    assert result["triggered"] is True
    assert result["reason"] == "TAKE_PROFIT"


def test_short_stop_and_target_use_ask_side():
    stop = protection_trigger(side="SHORT", bid=1.1110, ask=1.1111,
                              stop_loss_price=1.1110, take_profit_price=1.0900)
    target = protection_trigger(side="SHORT", bid=1.0899, ask=1.0900,
                                stop_loss_price=1.1200, take_profit_price=1.0900)
    assert stop["reason"] == "STOP_LOSS"
    assert stop["price_side"] == "ASK"
    assert target["reason"] == "TAKE_PROFIT"


def test_no_level_crossed_returns_no_trigger():
    result = protection_trigger(side="LONG", bid=1.1000, ask=1.1001,
                                stop_loss_price=1.0900, take_profit_price=1.1100)
    assert result["triggered"] is False
    assert result["reason"] is None


def test_invalid_quote_or_side_is_rejected():
    with pytest.raises(ValueError, match="quote"):
        protection_trigger(side="LONG", bid=1.2, ask=1.1,
                           stop_loss_price=1.0, take_profit_price=None)
    with pytest.raises(ValueError, match="side"):
        protection_trigger(side="BUY", bid=1.0, ask=1.1,
                           stop_loss_price=0.9, take_profit_price=None)
