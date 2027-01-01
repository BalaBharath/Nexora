from apps.api.app.services.paper_forward_validation import calculate_forward_metrics


def test_forward_metrics_keep_equal_weight_returns_not_account_equity():
    positions = [
        {"position_id": "1", "symbol": "EURUSD", "side": "LONG", "quantity_units": 1000,
         "entry_price": 1.1, "net_pnl": 1.1, "opened_at": "2026-12-01T10:00:00+00:00",
         "closed_at": "2026-12-01T11:00:00+00:00"},
        {"position_id": "2", "symbol": "GBPUSD", "side": "SHORT", "quantity_units": 1000,
         "entry_price": 1.25, "net_pnl": -2.5, "opened_at": "2026-12-02T10:00:00+00:00",
         "closed_at": "2026-12-02T11:00:00+00:00"},
    ]
    report = calculate_forward_metrics(positions, minimum_trades=2, minimum_active_days=2)
    assert report["closed_trade_count"] == 2
    assert report["active_days_with_closes"] == 2
    assert report["status"] == "NOT_READY_FOR_FURTHER_PROMOTION"
    assert "not a broker account" in report["interpretation"]
    assert report["normalized_curve"][-1]["index_value"] < 10000


def test_forward_metrics_require_minimum_trade_and_active_day_evidence():
    report = calculate_forward_metrics([], minimum_trades=1, minimum_active_days=1)
    assert report["status"] == "INSUFFICIENT_EVIDENCE"
    assert report["closed_trade_count"] == 0
    assert report["normalized_equal_weight_index"] == 10000.0
