from apps.api.app.services.live_tick_bars import TIMEFRAME_MS as BAR_TIMEFRAMES
from apps.api.app.services.live_intelligence import TIMEFRAME_MS as INTELLIGENCE_TIMEFRAMES


def test_live_bar_and_intelligence_timeframes_are_aligned():
    expected = {
        "1m": 60_000,
        "5m": 300_000,
        "15m": 900_000,
        "30m": 1_800_000,
        "1h": 3_600_000,
        "4h": 14_400_000,
        "1d": 86_400_000,
    }
    assert BAR_TIMEFRAMES == expected
    assert INTELLIGENCE_TIMEFRAMES == expected
