INSTRUMENTS = [
    {"symbol": "EURUSD", "name": "Euro / US Dollar", "asset_class": "FOREX", "base": "EUR", "quote": "USD", "research_only": True},
    {"symbol": "GBPUSD", "name": "British Pound / US Dollar", "asset_class": "FOREX", "base": "GBP", "quote": "USD", "research_only": True},
    {"symbol": "USDJPY", "name": "US Dollar / Japanese Yen", "asset_class": "FOREX", "base": "USD", "quote": "JPY", "research_only": True},
    {"symbol": "AUDUSD", "name": "Australian Dollar / US Dollar", "asset_class": "FOREX", "base": "AUD", "quote": "USD", "research_only": True},
    {"symbol": "USDCAD", "name": "US Dollar / Canadian Dollar", "asset_class": "FOREX", "base": "USD", "quote": "CAD", "research_only": True},
    {"symbol": "USDCHF", "name": "US Dollar / Swiss Franc", "asset_class": "FOREX", "base": "USD", "quote": "CHF", "research_only": True},
    {"symbol": "NZDUSD", "name": "New Zealand Dollar / US Dollar", "asset_class": "FOREX", "base": "NZD", "quote": "USD", "research_only": True},
]

TIMEFRAMES = {
    "1m": "SHORT_TERM",
    "5m": "SHORT_TERM",
    "15m": "INTRADAY",
    "30m": "INTRADAY",
    "1h": "INTRADAY",
    "4h": "SWING",
    "1d": "SWING",
}


def get_instruments():
    return [dict(item) for item in INSTRUMENTS]


def get_instrument(symbol: str):
    key = symbol.upper().replace("/", "").strip()
    return next((dict(item) for item in INSTRUMENTS if item["symbol"] == key), None)


def validate_timeframe(timeframe: str):
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"Unsupported timeframe: {timeframe}. Use {', '.join(TIMEFRAMES)}")
    return TIMEFRAMES[timeframe]
