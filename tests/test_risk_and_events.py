from apps.api.app.services.risk import evaluate_candidate
from apps.api.app.services.event_store import record_event,list_events

def test_risk_vetoes_cost_negative_edge():
    item={'expected_net_bps':-1,'confidence':.8,'entry_price':1}
    assert not evaluate_candidate(item)['eligible']

def test_event_store_deduplicates(client):
    x=record_event('NEWS','2026-12-30T10:00:00+00:00','test',{'title':'same'},event_key='stable-key')
    y=record_event('NEWS','2026-12-30T10:00:00+00:00','test',{'title':'same'},event_key='stable-key')
    assert x['event_id']==y['event_id']
    assert len([e for e in list_events() if e['event_key']=='stable-key'])==1
