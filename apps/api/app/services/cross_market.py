from .market_data import get_bars
from ..domain.instruments import INSTRUMENTS

def currency_strength(timeframe="1h",limit=100):
    scores={c:[] for c in ("USD","EUR","GBP","JPY","AUD","CAD","CHF","NZD")}
    for item in INSTRUMENTS:
        bars=get_bars(item["symbol"],timeframe,limit=limit)
        if len(bars)<2: continue
        change=(bars[-1]["close"]/bars[0]["close"]-1)*100
        scores[item["base"]].append(change); scores[item["quote"]].append(-change)
    return [{"currency":k,"score":round(sum(v)/len(v),5) if v else None,"pairs_available":len(v)} for k,v in scores.items()]

def rolling_pair_correlations(timeframe="1h",limit=200):
    import numpy as np
    data={}
    for item in INSTRUMENTS:
        bars=get_bars(item["symbol"],timeframe,limit=limit)
        if len(bars)>3:
            values=[b["close"] for b in bars]
            data[item["symbol"]]=np.diff(np.log(values))
    results=[]
    keys=list(data)
    for i,a in enumerate(keys):
        for b in keys[i+1:]:
            n=min(len(data[a]),len(data[b]))
            corr=float(np.corrcoef(data[a][-n:],data[b][-n:])[0,1]) if n>2 else None
            results.append({"symbol_a":a,"symbol_b":b,"correlation":round(corr,4) if corr is not None and np.isfinite(corr) else None,"observations":n})
    return results
