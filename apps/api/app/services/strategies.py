from uuid import uuid4
from .features import ema, rsi

STRATEGIES={
 "ema_trend":{"name":"EMA Trend Baseline","horizon":"INTRADAY","status":"RESEARCH_ONLY"},
 "rsi_reversion":{"name":"RSI Mean-Reversion Baseline","horizon":"SHORT_TERM","status":"RESEARCH_ONLY"},
}

def generate_candidates(symbol, timeframe, bars, estimated_cost_bps=4.0):
    if len(bars)<55: return []
    close=[b["close"] for b in bars]
    fast=ema(close,20); slow=ema(close,50); last=close[-1]
    r=rsi(close,14)
    out=[]
    if fast[-1]>slow[-1] and fast[-2]<=slow[-2]: direction="LONG"
    elif fast[-1]<slow[-1] and fast[-2]>=slow[-2]: direction="SHORT"
    else: direction=None
    if direction:
        gross=abs((fast[-1]/slow[-1])-1)*10000*2.5
        out.append(_candidate(symbol,timeframe,"ema_trend",direction,last,gross,estimated_cost_bps,0.52))
    if r is not None and r<25:
        out.append(_candidate(symbol,timeframe,"rsi_reversion","LONG",last,18.0,estimated_cost_bps,0.48))
    elif r is not None and r>75:
        out.append(_candidate(symbol,timeframe,"rsi_reversion","SHORT",last,18.0,estimated_cost_bps,0.48))
    return out

def _candidate(symbol,timeframe,strategy,direction,price,gross,cost,confidence):
    return {"candidate_id":str(uuid4()),"symbol":symbol,"timeframe":timeframe,
      "strategy_id":strategy,"horizon":"SHORT_TERM" if timeframe in ("1m","5m") else "INTRADAY" if timeframe in ("15m","1h") else "SWING",
      "direction":direction,"entry_price":float(price),"stop_price":float(price*(0.995 if direction=="LONG" else 1.005)),
      "target_price":float(price*(1.01 if direction=="LONG" else .99)),"expected_gross_bps":round(gross,4),
      "estimated_cost_bps":float(cost),"expected_net_bps":round(gross-cost,4),"confidence":confidence}
