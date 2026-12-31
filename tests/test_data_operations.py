from contextlib import contextmanager
from datetime import date
import sqlite3

import pytest

from apps.api.app.services import data_operations


def test_download_plan_is_dry_run_and_reports_unknown_samples(monkeypatch):
    monkeypatch.setattr(data_operations, "get_data_operations_summary", lambda provider_id: {
        "historical_ticks": {"symbols": [
            {"symbol": symbol, "complete_days": 0,
             "average_raw_bytes_per_complete_day": None,
             "average_parquet_bytes_per_complete_day": None}
            for symbol in data_operations.ACTIVE_SYMBOLS
        ]}
    })
    result = data_operations.plan_tick_download(
        ["EURUSD", "GBPUSD"], date(2024, 1, 15), date(2024, 1, 21)
    )
    assert result["weekday_count_estimate"] == 5
    assert result["weekday_object_estimate"] == 10
    assert result["estimated_raw_plus_parquet_bytes"] is None
    assert result["estimated_size_is_complete_for_all_selected_pairs"] is False
    assert result["network_requests_made"] == 0
    assert result["download_started"] is False


def test_missing_archive_files_are_not_counted_as_zero_byte_size_samples(tmp_path, monkeypatch):
    data_root = tmp_path / ".data"
    data_root.mkdir()
    database_path = data_root / "quant_local.sqlite3"
    database_path.write_bytes(b"")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("CREATE TABLE pit_facts(fact_type TEXT, source_name TEXT); CREATE TABLE pit_bars(bar_id TEXT);")

    @contextmanager
    def fake_db_session():
        yield conn

    monkeypatch.setattr(data_operations.config, "DATA_DIR", data_root)
    monkeypatch.setattr(data_operations.config, "DB_PATH", database_path)
    monkeypatch.setattr(data_operations, "db_session", fake_db_session)
    monkeypatch.setattr(data_operations, "_archive_rows", lambda provider_id: [{
        "symbol": "EURUSD", "session_date": "2024-01-15", "status": "COMPLETE",
        "raw_size_bytes": 12345, "tick_count": 100, "valid_tick_count": 99,
        "invalid_tick_count": 1, "raw_path": "raw_ticks/missing.bi5",
        "parquet_path": "ticks/missing.parquet",
    }])

    result = data_operations.get_data_operations_summary()
    eurusd = next(item for item in result["historical_ticks"]["symbols"] if item["symbol"] == "EURUSD")
    assert eurusd["complete_days"] == 1
    assert eurusd["sample_days_for_estimate"] == 0
    assert eurusd["missing_archive_file_days"] == 1
    assert eurusd["average_raw_bytes_per_complete_day"] is None
    assert eurusd["average_parquet_bytes_per_complete_day"] is None
    assert result["historical_ticks"]["daily_estimate_complete_for_all_seven_pairs"] is False
    conn.close()


def test_download_plan_validates_provider_pair_and_range():
    with pytest.raises(ValueError, match="Dukascopy S3 only"):
        data_operations.plan_tick_download(
            ["EURUSD"], date(2024, 1, 1), date(2024, 1, 2), provider_id="other_provider"
        )
    with pytest.raises(ValueError, match="Unsupported Forex"):
        data_operations.plan_tick_download(["XAUUSD"], date(2024, 1, 1), date(2024, 1, 2))
    with pytest.raises(ValueError, match="31 calendar days"):
        data_operations.plan_tick_download(["EURUSD"], date(2024, 1, 1), date(2024, 2, 1))


def test_bulk_pit_import_uses_local_archive_only(monkeypatch):
    calls = []

    def fake_import(symbol, timeframe, start_date, end_date, provider_id, delay):
        calls.append((symbol, timeframe, start_date, end_date, provider_id, delay))
        return {"rows_inserted": 2, "duplicates_ignored": 1}

    from apps.api.app.services import point_in_time
    monkeypatch.setattr(point_in_time, "import_tick_archive_range", fake_import)
    result = data_operations.import_tick_archive_batch_to_pit(
        symbols=["eurusd", "GBPUSD", "EURUSD"], timeframe="5m",
        start_date=date(2024, 1, 15), end_date=date(2024, 1, 17),
        source_delay_seconds=2.0,
    )
    assert [call[0] for call in calls] == ["EURUSD", "GBPUSD"]
    assert result["rows_inserted"] == 4
    assert result["duplicates_ignored"] == 2
    assert result["network_requests_made"] == 0


def test_bulk_pit_import_enforces_safe_bar_limit():
    with pytest.raises(ValueError, match="10,000-bar safety limit"):
        data_operations.import_tick_archive_batch_to_pit(
            symbols=["EURUSD"], timeframe="1m",
            start_date=date(2024, 1, 1), end_date=date(2024, 1, 10),
        )


def test_data_operations_endpoints_are_available_and_non_network(client):
    summary = client.get("/api/data-ops/summary")
    assert summary.status_code == 200
    assert summary.json()["network_requests_made"] == 0

    plan = client.get("/api/data-ops/plan", params={
        "start_date": "2024-01-15", "end_date": "2024-01-16",
        "symbols": "EURUSD,GBPUSD",
    })
    assert plan.status_code == 200
    assert plan.json()["network_requests_made"] == 0
    assert plan.json()["download_started"] is False

    invalid = client.get("/api/data-ops/plan", params={
        "start_date": "2024-01-15", "end_date": "2024-01-16", "symbols": "XAUUSD",
    })
    assert invalid.status_code == 400
