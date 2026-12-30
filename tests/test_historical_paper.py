from datetime import datetime, timedelta, timezone


def test_historical_paper_requires_archived_data(client):
    response = client.post('/api/historical-paper/run', json={
        'symbols': ['EURUSD'],
        'timeframe': '1h',
        'start_date': '2025-01-01',
        'end_date': '2025-01-31',
        'initial_capital': 100000,
    })
    assert response.status_code == 400
    assert 'No selected market has enough stored bars' in response.json()['detail']


def test_historical_paper_returns_summary_not_order_list(client):
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    rows = ['timestamp,open,high,low,close,volume']
    for index in range(140):
        # A gently oscillating series gives the baseline engine deterministic,
        # valid OHLC bars while exercising date-window filtering and replay.
        base = 1.10 + (index * 0.00025) + ((-1) ** (index // 12)) * 0.003
        stamp = (start + timedelta(hours=index)).isoformat()
        rows.append(f'{stamp},{base:.6f},{base + 0.001:.6f},{base - 0.001:.6f},{base + 0.0002:.6f},100')
    upload = client.post('/api/data/import-csv?symbol=EURUSD&timeframe=1h', files={'file': ('EURUSD.csv', '\n'.join(rows).encode(), 'text/csv')})
    assert upload.status_code == 200

    response = client.post('/api/historical-paper/run', json={
        'symbols': ['EURUSD'],
        'timeframe': '1h',
        'start_date': '2024-01-01',
        'end_date': '2024-01-10',
        'initial_capital': 100000,
        'strategy_id': 'ema_trend',
        'cost_bps_per_side': 2,
        'slippage_bps_per_side': 1,
        'position_fraction': 0.1,
    })
    assert response.status_code == 200
    result = response.json()
    assert result['mode'] == 'HISTORICAL_PAPER'
    assert result['requested_symbols'] == ['EURUSD']
    assert result['processed_symbols'] == ['EURUSD']
    assert result['ending_capital'] == round(result['initial_capital'] + result['net_pnl'], 2)
    assert 'trades_detail' not in result
    assert 'order_list' not in result
    runs = client.get('/api/historical-paper/runs')
    assert runs.status_code == 200
    assert runs.json()['items'][0]['backtest_id'] == result['backtest_id']
