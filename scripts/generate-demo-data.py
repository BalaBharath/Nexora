from pathlib import Path
import csv, math, random
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data'/'demo'; OUT.mkdir(parents=True,exist_ok=True)
SYMBOLS={'EURUSD':1.08,'GBPUSD':1.27,'USDJPY':150.0,'AUDUSD':.66,'USDCAD':1.36,'USDCHF':.89,'NZDUSD':.61,'XAUUSD':2050.0}
random.seed(20261230)
for symbol,start in SYMBOLS.items():
    path=OUT/f'{symbol}.csv'; price=start
    with path.open('w',newline='',encoding='utf-8') as f:
        writer=csv.writer(f); writer.writerow(['timestamp','open','high','low','close','volume'])
        # Deterministic synthetic series, 700 hourly observations, no external data.
        for i in range(700):
            drift=0.00003*math.sin(i/37)+0.000015*math.sin(i/9)
            # Final section is intentionally trending so the sample dashboard can
            # demonstrate candidate -> risk gate -> paper flow. This is synthetic.
            if i >= 680: drift += 0.0025
            shock=random.gauss(0,0.00020 if i >= 680 else (0.00075 if symbol!='XAUUSD' else 0.0011))
            change=drift+shock; o=price; c=price*(1+change)
            spread=abs(random.gauss(0.00025 if symbol!='XAUUSD' else 0.00045,0.00008))
            hi=max(o,c)*(1+spread); lo=min(o,c)*(1-spread)
            ts=f'2026-11-01T{i//24:02d}:{(i%24):02d}:00+00:00'
            # Use real hourly date arithmetic to keep the demo timestamps valid.
            from datetime import datetime,timedelta,timezone
            dt=datetime(2026,11,1,tzinfo=timezone.utc)+timedelta(hours=i)
            writer.writerow([dt.isoformat(),f'{o:.8f}',f'{hi:.8f}',f'{lo:.8f}',f'{c:.8f}',random.randint(10,800)])
            price=c
    print(path)
