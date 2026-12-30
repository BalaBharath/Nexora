from uuid import uuid4
from .market_data import get_bars
from ..domain.instruments import get_instrument
from .features import ema, rsi_series
from .event_store import utc_now
from ..core.database import db_session
import json

def run_backtest(symbol,timeframe,strategy_id,initial_equity=10000,cost_bps_per_side=2.0,slippage_bps_per_side=1.0,position_fraction=.1):
    if not get_instrument(symbol):
        raise ValueError(f"Unknown Forex research pair: {symbol}")
    bars=get_bars(symbol,timeframe,limit=20000)
    if len(bars)<60: raise ValueError("At least 60 bars are required for the baseline backtest")
    closes=[x["close"] for x in bars]
    f=ema(closes,20); s=ema(closes,50); rs=rsi_series(closes,14)
    equity=float(initial_equity); peak=equity; max_dd=0.0; side=0; entry=0.0; trades=[]; cost_total=0.0
    per_side=(cost_bps_per_side+slippage_bps_per_side)/10000
    for i in range(51,len(bars)):
        # Signal uses the previous completed bar; simulated execution occurs at this bar open.
        signal=0; signal_index=i-1
        if strategy_id=="ema_trend":
            if f[signal_index]>s[signal_index] and f[signal_index-1]<=s[signal_index-1]: signal=1
            elif f[signal_index]<s[signal_index] and f[signal_index-1]>=s[signal_index-1]: signal=-1
        elif strategy_id=="rsi_reversion":
            if rs[signal_index] is not None and rs[signal_index]<25: signal=1
            elif rs[signal_index] is not None and rs[signal_index]>75: signal=-1
        if side and (signal==-side or (strategy_id=="rsi_reversion" and signal==0)):
            exit_price=bars[i]["open"]; gross=(exit_price/entry-1)*side
            cost=2*per_side; net=gross-cost; pnl=equity*position_fraction*net
            equity+=pnl; cost_total+=cost*10000
            trades.append({"entry_index":entry_index,"exit_index":i,"side":"LONG" if side==1 else "SHORT","entry":entry,"exit":exit_price,"gross_return_pct":gross*100,"net_return_pct":net*100,"pnl":pnl})
            side=0
        if not side and signal:
            side=signal; entry=bars[i]["open"]; entry_index=i
        peak=max(peak,equity); max_dd=max(max_dd,(peak-equity)/peak if peak else 0)
    if side:
        exit_price=closes[-1]; gross=(exit_price/entry-1)*side; cost=2*per_side; net=gross-cost
        pnl=equity*position_fraction*net; equity+=pnl; cost_total+=cost*10000
        trades.append({"entry_index":entry_index,"exit_index":len(bars)-1,"side":"LONG" if side==1 else "SHORT","entry":entry,"exit":exit_price,"gross_return_pct":gross*100,"net_return_pct":net*100,"pnl":pnl})
        peak=max(peak,equity); max_dd=max(max_dd,(peak-equity)/peak if peak else 0)
    wins=[t for t in trades if t["pnl"]>0]; losses=[t for t in trades if t["pnl"]<0]
    gross_profit=sum(t["pnl"] for t in wins); gross_loss=abs(sum(t["pnl"] for t in losses))
    result={"backtest_id":str(uuid4()),"symbol":symbol,"timeframe":timeframe,"strategy_id":strategy_id,"bars":len(bars),"trades":len(trades),"initial_equity":initial_equity,"final_equity":round(equity,2),"net_return_pct":round((equity/initial_equity-1)*100,4),"max_drawdown_pct":round(max_dd*100,4),"win_rate":round(len(wins)/len(trades),4) if trades else 0,"profit_factor":round(gross_profit/gross_loss,4) if gross_loss else (None if gross_profit==0 else "INF"),"total_cost_bps":round(cost_total,4),"trades_detail":trades,"limitations":["bar-close execution assumption","no bid/ask reconstruction","no partial fills or queue modelling","no financing/swap or contract multiplier","synthetic demo results are not evidence"]}
    with db_session() as conn:
        conn.execute("INSERT INTO backtest_runs(backtest_id,created_at,symbol,timeframe,strategy_id,start_time,end_time,trades,net_return_pct,max_drawdown_pct,win_rate,profit_factor,total_cost_bps,config_json,result_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(result["backtest_id"],utc_now(),symbol,timeframe,strategy_id,bars[0]["timestamp"],bars[-1]["timestamp"],result["trades"],result["net_return_pct"],result["max_drawdown_pct"],result["win_rate"],result["profit_factor"] if isinstance(result["profit_factor"],(int,float)) else 0,result["total_cost_bps"],json.dumps({"initial_equity":initial_equity,"cost_bps_per_side":cost_bps_per_side,"slippage_bps_per_side":slippage_bps_per_side,"position_fraction":position_fraction}),json.dumps(result)))
    return result

def list_backtests(limit=50):
    with db_session() as conn: rows=conn.execute("SELECT * FROM backtest_runs ORDER BY created_at DESC LIMIT ?",(max(1,min(limit,200)),)).fetchall()
    return [dict(r) for r in rows]
