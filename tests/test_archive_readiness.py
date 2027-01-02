from __future__ import annotations

from collections import Counter
from datetime import date
import json
import sqlite3

import pytest

from apps.api.app.core import config
from apps.api.app.services import archive_readiness as readiness
from apps.api.app.services.tick_archive import upsert_tick_day
from apps.api.app.services.tick_bars import upsert_tick_bar_day


START = date(2024, 1, 1)
END = date(2024, 2, 5)


def test_514_readiness_plan_is_bounded_and_reports_zero_side_effects(client):
    plan = readiness.build_archive_readiness_plan(
        symbols=["eurusd", "GBPUSD", "EURUSD"],
        timeframes=["1m", "30m"],
        start_date=START,
        end_date=END,
    )
    assert plan["symbols"] == ["EURUSD", "GBPUSD"]
    assert plan["timeframes"] == ["1m", "30m"]
    assert plan["calendar_days"] == 36
    assert len(plan["audit_chunks"]) == 2
    assert plan["audit_chunks"][0]["calendar_days"] == 31
    assert plan["audit_chunks"][1]["calendar_days"] == 5
    assert plan["task_counts"]["maximum_download_chunks"] == 4
    assert plan["task_counts"]["maximum_bar_build_chunks"] == 8
    assert plan["download_configuration"]["download_started"] is False
    assert plan["safety"] == {
        "network_requests": 0,
        "database_writes": 0,
        "archive_writes": 0,
        "paper_orders_created": 0,
        "broker_orders_sent": 0,
        "live_trading_enabled": False,
    }


def test_515_storage_estimates_use_only_existing_paired_files_and_bar_samples(client, tmp_path):
    root = config.DATA_DIR
    raw = root / "raw_ticks" / "EURUSD" / "2024" / "01" / "02_ticks.bi5"
    ticks = root / "ticks" / "EURUSD" / "2024" / "01" / "02.parquet"
    bars = root / "tick_bars" / "EURUSD" / "1m" / "2024" / "01" / "02.parquet"
    for path in (raw, ticks, bars):
        path.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(b"r" * 100)
    ticks.write_bytes(b"t" * 200)
    bars.write_bytes(b"b" * 300)
    stamp = "2024-01-03T00:00:00+00:00"
    upsert_tick_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "session_date": "2024-01-02",
        "status": "COMPLETE", "raw_path": str(raw.relative_to(root)),
        "parquet_path": str(ticks.relative_to(root)), "raw_size_bytes": 100,
        "raw_sha256": "a" * 64, "parquet_sha256": "b" * 64,
        "tick_count": 10, "valid_tick_count": 10, "invalid_tick_count": 0,
        "attempted_at": stamp, "completed_at": stamp, "updated_at": stamp,
    })
    upsert_tick_bar_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "timeframe": "1m",
        "session_date": "2024-01-02", "status": "COMPLETE",
        "source_parquet_sha256": "b" * 64, "parquet_path": str(bars.relative_to(root)),
        "parquet_sha256": "c" * 64, "tick_count": 10, "bar_count": 2,
        "first_bucket_ts_ms": 1, "last_bucket_ts_ms": 2,
        "aggregation_version": "fixture", "attempted_at": stamp,
        "completed_at": stamp, "updated_at": stamp,
    })

    plan = readiness.build_archive_readiness_plan(
        symbols=["EURUSD"], timeframes=["1m"],
        start_date=date(2024, 1, 1), end_date=date(2024, 1, 5),
    )
    storage = plan["storage_preflight"]
    dataset = storage["estimates_by_symbol"][0]
    assert dataset["average_raw_bytes_per_complete_day"] == 100
    assert dataset["average_normalized_parquet_bytes_per_complete_day"] == 200
    assert dataset["timeframes"][0]["average_parquet_bytes_per_complete_day"] == 300
    assert storage["sampled_estimated_total_bytes"] == 5 * (100 + 200 + 300)
    assert storage["estimate_complete_for_every_selected_pair_and_timeframe"] is True


def test_516_planner_database_connection_is_strictly_read_only(client):
    connection = readiness._read_only_connection()
    try:
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("CREATE TABLE readiness_must_not_write (value INTEGER)")
    finally:
        connection.close()


def test_517_long_range_audit_aggregates_sequential_chunks_and_coverage_matrix(client, monkeypatch):
    calls = []

    def fake_audit(**kwargs):
        calls.append((kwargs["start_date"], kwargs["end_date"]))
        day = kwargs["start_date"].isoformat()
        return {
            "overall_status": "READY",
            "summary": {
                "complete_tick_manifests": 1, "complete_bar_manifests": 1,
                "tick_count": 10, "valid_tick_count": 10, "invalid_tick_count": 0,
                "bar_count": 2, "bar_tick_count": 10, "integrity_errors": 0,
                "warnings": 0, "tick_days": {"COMPLETE": 1}, "bar_days": {"COMPLETE": 1},
            },
            "items": [{
                "symbol": "EURUSD", "session_date": day, "tick_status": "COMPLETE",
                "errors": [], "warnings": [],
                "bars": [{"timeframe": "1m", "status": "COMPLETE",
                          "metrics": {"bar_count": 2, "tick_count": 10},
                          "errors": [], "warnings": []}],
            }],
        }

    monkeypatch.setattr(readiness, "audit_historical_tick_archive", fake_audit)
    result = readiness.audit_archive_readiness_range(
        symbols=["EURUSD"], timeframes=["1m"], start_date=START, end_date=END,
        verify_checksums=False,
    )
    assert len(calls) == 2
    assert calls[0] == (date(2024, 1, 1), date(2024, 1, 31))
    assert calls[1] == (date(2024, 2, 1), date(2024, 2, 5))
    assert result["status"] == "READY"
    assert result["research_ready"] is True
    assert result["summary"]["audit_chunks_completed"] == 2
    assert result["summary"]["complete_tick_manifests"] == 2
    assert result["coverage_matrix"][0]["complete_tick_days"] == 2
    assert result["coverage_matrix"][0]["timeframes"][0]["complete_bar_count"] == 4
    assert result["safety"]["database_writes"] == 0
    assert result["safety"]["archive_writes"] == 0


def test_518_missing_weekday_manifests_keep_range_out_of_research_ready_state(client, monkeypatch):
    def fake_audit(**kwargs):
        return {
            "overall_status": "READY_WITH_WARNINGS",
            "summary": {
                "complete_tick_manifests": 0, "complete_bar_manifests": 0,
                "tick_count": 0, "valid_tick_count": 0, "invalid_tick_count": 0,
                "bar_count": 0, "bar_tick_count": 0, "integrity_errors": 0,
                "warnings": 1, "tick_days": {"MISSING_MANIFEST": 1}, "bar_days": {},
            },
            "items": [{
                "symbol": "EURUSD", "session_date": "2024-01-01",
                "tick_status": "MISSING_MANIFEST", "errors": [],
                "warnings": [{"code": "MISSING_TICK_MANIFEST", "message": "missing"}],
                "bars": [{"timeframe": "1m", "status": "MISSING_MANIFEST",
                          "metrics": None, "errors": [], "warnings": []}],
            }],
        }

    monkeypatch.setattr(readiness, "audit_historical_tick_archive", fake_audit)
    result = readiness.audit_archive_readiness_range(
        symbols=["EURUSD"], timeframes=["1m"], start_date=START, end_date=START,
    )
    assert result["status"] == "NO_ARCHIVE_DATA"
    assert result["research_ready"] is False
    assert result["summary"]["warning_codes"]["MISSING_TICK_MANIFEST"] == 1


def test_readiness_plan_api_is_registered_and_does_not_download(client):
    response = client.get("/api/data-ops/readiness-plan", params={
        "start_date": "2024-01-01", "end_date": "2024-01-03",
        "symbols": "EURUSD,GBPUSD", "timeframes": "1m,1h",
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["symbols"] == ["EURUSD", "GBPUSD"]
    assert body["safety"]["network_requests"] == 0
    assert body["download_configuration"]["download_started"] is False


def test_readiness_report_is_written_only_when_explicit_save_is_called(client):
    report = {"status": "READY", "safety": {"archive_writes": 0}}
    path = readiness.save_archive_readiness_report(report)
    report_path = __import__("pathlib").Path(path)
    assert report_path.is_file()
    assert report_path.parent == (config.DATA_DIR / "archive_readiness").resolve()
    assert json.loads(report_path.read_text(encoding="utf-8")) == report


def test_readiness_rejects_invalid_timeframes_and_unsafe_range(client):
    with pytest.raises(ValueError, match="Unsupported timeframe"):
        readiness.build_archive_readiness_plan(
            symbols=["EURUSD"], timeframes=["2m"], start_date=START, end_date=END,
        )
    with pytest.raises(ValueError, match="cannot exceed"):
        readiness.build_archive_readiness_plan(
            symbols=["EURUSD"], timeframes=["1m"], start_date=START,
            end_date=date(2130, 1, 1),
        )
