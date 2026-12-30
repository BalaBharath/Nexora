from math import isfinite

def ema(values, period):
    if period<1: raise ValueError("period must be positive")
    if not values: return []
    alpha=2/(period+1); result=[float(values[0])]
    for value in values[1:]: result.append(alpha*float(value)+(1-alpha)*result[-1])
    return result

def rsi(values, period=14):
    if period<2: raise ValueError("period must be at least 2")
    if len(values)<period+1: return None
    gains=[]; losses=[]
    for a,b in zip(values[:-1],values[1:]):
        d=float(b)-float(a); gains.append(max(d,0)); losses.append(max(-d,0))
    avg_g=sum(gains[:period])/period; avg_l=sum(losses[:period])/period
    for i in range(period,len(gains)):
        avg_g=((period-1)*avg_g+gains[i])/period
        avg_l=((period-1)*avg_l+losses[i])/period
    if avg_l==0: return 100.0
    return 100-(100/(1+avg_g/avg_l))

def atr(bars, period=14):
    if len(bars)<period+1: return None
    trs=[]
    for previous,current in zip(bars[:-1],bars[1:]):
        trs.append(max(current["high"]-current["low"],abs(current["high"]-previous["close"]),abs(current["low"]-previous["close"])))
    value=sum(trs[:period])/period
    for item in trs[period:]: value=((period-1)*value+item)/period
    return value

def summarize(bars):
    if not bars: return {"bars":0,"status":"NO_DATA"}
    closes=[b["close"] for b in bars]
    e20=ema(closes,20)[-1]; e50=ema(closes,50)[-1]
    ret=(closes[-1]/closes[-2]-1)*10000 if len(closes)>1 else 0
    return {"bars":len(bars),"last_close":closes[-1],"ema20":e20,"ema50":e50,
            "rsi14":rsi(closes,14),"atr14":atr(bars,14),"last_return_bps":ret,
            "trend":"UP" if e20>e50 else "DOWN" if e20<e50 else "FLAT",
            "status":"READY" if len(bars)>=50 else "WARMING_UP"}


def rsi_series(values, period=14):
    """Return Wilder RSI for every index, using None during warm-up."""
    if period < 2: raise ValueError("period must be at least 2")
    result=[None]*len(values)
    if len(values)<period+1: return result
    gains=[]; losses=[]
    for a,b in zip(values[:-1],values[1:]):
        delta=float(b)-float(a); gains.append(max(delta,0)); losses.append(max(-delta,0))
    avg_g=sum(gains[:period])/period; avg_l=sum(losses[:period])/period
    result[period]=100.0 if avg_l==0 else 100-(100/(1+avg_g/avg_l))
    for index in range(period+1,len(values)):
        delta_index=index-1
        avg_g=((period-1)*avg_g+gains[delta_index])/period
        avg_l=((period-1)*avg_l+losses[delta_index])/period
        result[index]=100.0 if avg_l==0 else 100-(100/(1+avg_g/avg_l))
    return result
