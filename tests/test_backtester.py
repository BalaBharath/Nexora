from apps.api.app.services.market_data import import_csv_bytes
from apps.api.app.services.backtester import run_backtest

def test_backtest_runs_and_persists(client):
    rows=['timestamp,open,high,low,close,volume']; p=1.0
    for i in range(160):
        p*=1+(0.0008 if i%70<35 else -0.0007)
        rows.append(f'2026-01-{1+i//24:02d}T{i%24:02d}:00:00+00:00,{p},{p*1.001},{p*.999},{p},100')
    import_csv_bytes('\n'.join(rows).encode(),'EURUSD','1h')
    result=run_backtest('EURUSD','1h','ema_trend')
    assert result['bars']==160 and result['trades']>=0 and 'max_drawdown_pct' in result
