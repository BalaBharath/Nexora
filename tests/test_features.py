from apps.api.app.services.features import ema,rsi,atr,summarize

def bars(values): return [{'open':v,'high':v+1,'low':v-1,'close':v,'volume':1} for v in values]

def test_ema_tracks_values():
    result=ema([1,2,3,4],3)
    assert len(result)==4 and result[-1]>result[0]

def test_rsi_uptrend_is_100(): assert rsi(list(range(20)),14)==100.0

def test_atr_positive(): assert atr(bars(list(range(20,40))),14)>0

def test_summarize_warming_up(): assert summarize(bars(list(range(20,30))))['status']=='WARMING_UP'
