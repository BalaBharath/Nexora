def test_health_and_registry(client):
    assert client.get('/api/health').json()['live_trading_enabled'] is False
    items=client.get('/api/instruments').json()['items']
    assert len(items) == 7 and all(x['asset_class'] == 'FOREX' for x in items)
    assert client.get('/api/market/bars?symbol=XAUUSD&timeframe=1h').status_code == 400

def test_event_api_archives_manual_event(client):
    payload={'event_type':'MACRO','event_time':'2026-12-30T10:00:00Z','source':'test','title':'Test release','content':'Not a real event'}
    assert client.post('/api/events',json=payload).status_code==200
    assert len(client.get('/api/events').json()['items']) == 1
    deferred = {**payload, 'symbol': 'XAUUSD', 'title': 'Deferred asset event'}
    assert client.post('/api/events', json=deferred).status_code == 400

def test_demo_load_endpoint(client):
    # Demo route depends on bundled fixture files and the test environment project root.
    response=client.post('/api/demo/load')
    assert response.status_code==200
    assert len(response.json()['loaded']) == 7
    assert all(item['symbol'] != 'XAUUSD' for item in response.json()['loaded'])


def test_scan_archives_observations_without_orders(client):
    loaded=client.post('/api/demo/load')
    assert loaded.status_code==200
    result=client.post('/api/scan?timeframe=1h&estimated_cost_bps=4').json()
    assert result['orders_placed']==0
    assert result['decision']['action'] in ('NO_TRADE','CANDIDATES_AVAILABLE')
    assert len(client.get('/api/events').json()['items']) >= 7
    runs=client.get('/api/agent-runs').json()['items']
    assert any(x['agent_id']=='global_orchestrator' for x in runs)
    assert any(x['parent_run_id'] for x in runs)
    assert result['ranked_candidates'], 'Synthetic fixture should provide a demo candidate'
    candidate=result['ranked_candidates'][0]
    order=client.post('/api/paper/orders',json={'candidate_id':candidate['candidate_id'],'quantity':10})
    assert order.status_code==200 and order.json()['simulated'] is True
    position_id=order.json()['position_id']
    closed=client.post(f'/api/paper/positions/{position_id}/close')
    assert closed.status_code==200 and closed.json()['status']=='CLOSED'

