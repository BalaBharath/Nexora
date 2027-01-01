from apps.api.app.services.portfolio_risk import (
    MAX_OPEN_POSITIONS, MAX_OPEN_POSITIONS_PER_SYMBOL, evaluate_paper_entry,
)


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, *_args):
        # The Build 2.7 circuit-breaker integration reads its optional policy
        # separately from the open-position query. This fixture has no policy.
        if "live_paper_risk_policy" in sql:
            return FakeResult([])
        return FakeResult(self.rows)


# Nexora Build 2.6–2.8 Hotfix 2: SQLite policy-query-aware test double.


def position(symbol, index=0):
    return {
        "position_id": str(index), "symbol": symbol, "side": "LONG",
        "quantity_units": 10000, "entry_price": 1.1, "opened_at": "2026-12-31T00:00:00+00:00",
        "provider_id": "mt5", "broker_label": "demo",
    }


def test_initial_policy_is_conservative_and_explicit():
    assert MAX_OPEN_POSITIONS == 5
    assert MAX_OPEN_POSITIONS_PER_SYMBOL == 1


def test_new_pair_is_approved_below_position_limit():
    result = evaluate_paper_entry(symbol="EURUSD", side="LONG", quantity_units=10000,
                                  conn=FakeConnection([position("GBPUSD")]))
    assert result["approved"] is True


def test_duplicate_pair_is_rejected():
    result = evaluate_paper_entry(symbol="EURUSD", side="SHORT", quantity_units=10000,
                                  conn=FakeConnection([position("EURUSD")]))
    assert result["approved"] is False
    assert "open EURUSD position already exists" in result["reasons"][0]


def test_portfolio_position_limit_is_rejected():
    rows = [position(symbol, i) for i, symbol in enumerate(
        ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD"]
    )]
    result = evaluate_paper_entry(symbol="USDCHF", side="LONG", quantity_units=10000,
                                  conn=FakeConnection(rows))
    assert result["approved"] is False
    assert "Portfolio position limit reached" in result["reasons"][0]
