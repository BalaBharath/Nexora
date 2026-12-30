from datetime import datetime, timedelta, timezone
from pathlib import Path
import csv
import math
import random

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "demo"
OUT.mkdir(parents=True, exist_ok=True)

SYMBOLS = {
    "EURUSD": 1.08,
    "GBPUSD": 1.27,
    "USDJPY": 150.0,
    "AUDUSD": 0.66,
    "USDCAD": 1.36,
    "USDCHF": 0.89,
    "NZDUSD": 0.61,
}
random.seed(20261230)

for symbol, start_price in SYMBOLS.items():
    path = OUT / f"{symbol}.csv"
    price = start_price
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for index in range(700):
            drift = 0.00003 * math.sin(index / 37) + 0.000015 * math.sin(index / 9)
            if index >= 680:
                drift += 0.0025
            shock = random.gauss(0, 0.00020 if index >= 680 else 0.00075)
            change = drift + shock
            open_price = price
            close_price = price * (1 + change)
            spread_proxy = abs(random.gauss(0.00025, 0.00008))
            high = max(open_price, close_price) * (1 + spread_proxy)
            low = min(open_price, close_price) * (1 - spread_proxy)
            timestamp = datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(hours=index)
            writer.writerow([
                timestamp.isoformat(), f"{open_price:.8f}", f"{high:.8f}",
                f"{low:.8f}", f"{close_price:.8f}", random.randint(10, 800),
            ])
            price = close_price
    print(path)
