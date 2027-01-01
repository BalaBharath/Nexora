def test_quote_reliability_route_is_read_only(client):
    response = client.get('/api/risk/reliability')
    assert response.status_code == 200
    payload = response.json()
    assert payload['live_trading_enabled'] is False
    assert len(payload['items']) == 7


def test_contract_margin_route_returns_offline_estimate(client):
    response = client.post('/api/risk/contract-margin/calculate', json={
        'symbol': 'EURUSD', 'lots': 0.1, 'contract_size_units': 100000,
        'minimum_lots': 0.01, 'lot_step': 0.01, 'leverage': 30,
        'reference_price': 1.1, 'quote_to_usd_rate': 1,
        'account_equity_usd': 10000, 'existing_margin_used_usd': 0,
        'max_margin_usage_pct': 50,
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload['approved'] is True
    assert payload['creates_order'] is False


def test_contract_margin_rejects_unknown_pair(client):
    response = client.post('/api/risk/contract-margin/calculate', json={
        'symbol': 'BTCUSD', 'lots': 0.1, 'contract_size_units': 100000,
        'minimum_lots': 0.01, 'lot_step': 0.01, 'leverage': 30,
        'reference_price': 1.1, 'quote_to_usd_rate': 1,
        'account_equity_usd': 10000,
    })
    assert response.status_code == 400


def test_historical_paper_schema_accepts_opt_in_risk_profile():
    from apps.api.app.domain.schemas import HistoricalPaperRequest
    request = HistoricalPaperRequest(
        symbols=['EURUSD'], timeframe='1h', start_date='2026-01-01', end_date='2026-01-31',
        risk_controls_enabled=True, stop_loss_pct=1.0, take_profit_pct=2.0,
        risk_per_trade_pct=0.5, daily_loss_limit_pct=3.0, max_drawdown_limit_pct=10.0,
    )
    assert request.risk_controls_enabled is True
    assert request.risk_per_trade_pct == 0.5



def test_quote_reliability_audit_schema_is_append_only():
    import sqlite3
    import pytest
    from apps.api.app.services.paper_risk_reliability import RELIABILITY_SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.executescript(RELIABILITY_SCHEMA)
    conn.execute(
        """INSERT INTO paper_quote_reliability_audits
           (audit_id,inspected_at,overall_status,fresh_count,stale_count,invalid_count,missing_count,payload_json)
           VALUES('a1','2027-01-01T00:00:00+00:00','DEGRADED',0,0,0,7,'{}')"""
    )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE paper_quote_reliability_audits SET overall_status='HEALTHY'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM paper_quote_reliability_audits")
