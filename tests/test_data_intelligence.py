from datetime import datetime, timedelta, timezone

import pytest

from apps.api.app.services.data_intelligence import (
    get_data_catalogue,
    get_data_quality,
    get_import_history,
    resample_bars,
)
from apps.api.app.services.market_data import import_csv_bytes, get_bars
from apps.api.app.core.database import db_session


def bars_csv(timestamps, base=1.1000):
    lines = ["timestamp,open,high,low,close,volume"]
    for index, timestamp in enumerate(timestamps):
        opening = base + index * 0.001
        closing = opening + 0.0005
        high = closing + 0.0002
        low = opening - 0.0002
        lines.append(f"{timestamp},{opening},{high},{low},{closing},{index + 1}")
    return "\n".join(lines).encode("utf-8")


def test_catalogue_and_import_history(client):
    start = datetime(2026, 1, 5, 0, tzinfo=timezone.utc)
    timestamps = [(start + timedelta(hours=i)).isoformat() for i in range(4)]
    import_csv_bytes(bars_csv(timestamps), "EURUSD", "1h", source="test-fixture")

    catalogue = get_data_catalogue()
    assert catalogue["summary"]["available_datasets"] == 1
    assert catalogue["summary"]["total_bars"] == 4
    assert catalogue["items"][0]["symbol"] == "EURUSD"
    assert catalogue["items"][0]["timeframe"] == "1h"
    assert get_import_history(10)[0]["rows_inserted"] == 4


def test_quality_reports_missing_weekday_interval(client):
    start = datetime(2026, 1, 5, 0, tzinfo=timezone.utc)
    timestamps = [
        start.isoformat(),
        (start + timedelta(hours=1)).isoformat(),
        (start + timedelta(hours=3)).isoformat(),
        (start + timedelta(hours=4)).isoformat(),
    ]
    import_csv_bytes(bars_csv(timestamps), "EURUSD", "1h")

    report = get_data_quality("EURUSD", "1h")
    assert report["quality_status"] == "POTENTIAL_GAPS"
    assert report["missing_interval_count"] == 1
    assert report["gap_segment_count"] == 1
    assert report["data_modified"] is False


def test_quality_excludes_full_weekend_intervals(client):
    friday = datetime(2026, 1, 9, 23, tzinfo=timezone.utc)
    monday = datetime(2026, 1, 12, 0, tzinfo=timezone.utc)
    import_csv_bytes(bars_csv([friday.isoformat(), monday.isoformat()]), "EURUSD", "1h")

    report = get_data_quality("EURUSD", "1h")
    assert report["missing_interval_count"] == 0
    assert report["quality_status"] == "GOOD"


def test_resample_builds_only_complete_aligned_bucket(client):
    start = datetime(2026, 1, 5, 0, tzinfo=timezone.utc)
    timestamps = [(start + timedelta(hours=i)).isoformat() for i in range(5)]
    import_csv_bytes(bars_csv(timestamps), "EURUSD", "1h")

    result = resample_bars("EURUSD", "1h", "4h")
    derived = get_bars("EURUSD", "4h")
    assert result["target_bars_created"] == 1
    assert result["incomplete_buckets_skipped"] == 1
    assert result["quality"] == "DERIVED"
    assert len(derived) == 1
    assert derived[0]["source"] == "resample:1h"
    assert derived[0]["quality"] == "DERIVED"
    assert derived[0]["open"] == pytest.approx(1.1)
    assert derived[0]["close"] == pytest.approx(1.1035)
    assert derived[0]["volume"] == 10


def test_resample_rejects_existing_target_and_daily_target(client):
    start = datetime(2026, 1, 5, 0, tzinfo=timezone.utc)
    source_times = [(start + timedelta(hours=i)).isoformat() for i in range(4)]
    target_times = [start.isoformat(), (start + timedelta(days=1)).isoformat()]
    import_csv_bytes(bars_csv(source_times), "EURUSD", "1h", source="source-test")
    import_csv_bytes(bars_csv(target_times), "EURUSD", "4h", source="native-target-test")

    with pytest.raises(ValueError, match="already contains bars"):
        resample_bars("EURUSD", "1h", "4h")
    with pytest.raises(ValueError, match="Daily resampling is disabled"):
        resample_bars("GBPUSD", "4h", "1d")


def test_resample_normalizes_offset_aware_timestamps(client):
    start = datetime(2026, 1, 5, 2, tzinfo=timezone(timedelta(hours=2)))
    rows = []
    for index in range(4):
        opening = 1.2 + index * 0.001
        closing = opening + 0.0005
        rows.append((
            "EURUSD", "1h", (start + timedelta(hours=index)).isoformat(),
            opening, closing + 0.0002, opening - 0.0002, closing,
            10.0, "offset-test", "VALID",
        ))
    with db_session() as conn:
        conn.executemany(
            "INSERT INTO bars(symbol,timeframe,timestamp,open,high,low,close,volume,source,quality) VALUES(?,?,?,?,?,?,?,?,?,?)",
            rows,
        )

    result = resample_bars("EURUSD", "1h", "4h")
    derived = get_bars("EURUSD", "4h")
    assert result["target_bars_created"] == 1
    assert derived[0]["timestamp"] == "2026-01-05T00:00:00+00:00"
