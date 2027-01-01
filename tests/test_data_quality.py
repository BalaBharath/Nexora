from __future__ import annotations

from datetime import date, datetime, time, timezone
import hashlib
import sqlite3

import pytest

from apps.api.app.core import config, database
from apps.api.app.core.database import init_db
from apps.api.app.services.data_quality import _read_only_db_session, audit_historical_tick_archive
from apps.api.app.services.tick_archive import NORMALIZER_VERSION, upsert_tick_day
from apps.api.app.services.tick_bars import build_tick_bars_range, upsert_tick_bar_day


FRIDAY = date(2024, 1, 5)


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "quant_local.sqlite3")
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "quant_local.sqlite3")
    init_db()



def test_audit_database_connection_is_strictly_read_only(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    with _read_only_db_session() as connection:
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("CREATE TABLE audit_must_not_write (value INTEGER)")
    with sqlite3.connect(tmp_path / "quant_local.sqlite3") as verification:
        exists = verification.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit_must_not_write'"
        ).fetchone()
    assert exists is None

def test_weekends_are_not_classified_as_missing_provider_sessions(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    result = audit_historical_tick_archive(
        symbols=["EURUSD"], start_date=date(2024, 1, 6), end_date=date(2024, 1, 7),
        timeframes=["1m"],
    )
    assert result["overall_status"] == "NO_ARCHIVE_DATA"
    assert result["summary"]["tick_days"] == {"EXPECTED_WEEKEND": 2}
    assert result["summary"]["warnings"] == 0
    assert result["safety"] == {
        "network_requests": 0, "archive_writes": 0,
        "database_writes": 0, "broker_execution_enabled": False,
    }


def test_missing_weekday_manifest_is_a_warning_not_a_failed_download(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    result = audit_historical_tick_archive(
        symbols=["EURUSD"], start_date=FRIDAY, end_date=FRIDAY, timeframes=["1m"],
    )
    assert result["overall_status"] == "NO_ARCHIVE_DATA"
    assert result["summary"]["tick_days"] == {"MISSING_MANIFEST": 1}
    assert result["summary"]["warnings"] == 1
    assert result["items"][0]["warnings"][0]["code"] == "MISSING_TICK_MANIFEST"


def test_failed_tick_manifest_blocks_readiness(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    upsert_tick_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "session_date": FRIDAY.isoformat(),
        "status": "FAILED", "error": "fixture failure", "updated_at": "2024-01-06T00:00:00+00:00",
    })
    result = audit_historical_tick_archive(
        symbols=["EURUSD"], start_date=FRIDAY, end_date=FRIDAY, timeframes=["1m"],
    )
    assert result["overall_status"] == "BLOCKED"
    assert result["summary"]["integrity_errors"] == 1
    assert result["items"][0]["errors"][0]["code"] == "TICK_DAY_FAILED"



def test_orphaned_bar_manifest_blocks_archive_readiness(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    upsert_tick_bar_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "timeframe": "1m",
        "session_date": FRIDAY.isoformat(), "status": "COMPLETE",
        "source_parquet_sha256": "a" * 64, "parquet_path": "orphan.parquet",
        "parquet_sha256": "b" * 64, "tick_count": 1, "bar_count": 1,
        "first_bucket_ts_ms": 1_704_412_800_000, "last_bucket_ts_ms": 1_704_412_800_000,
        "aggregation_version": "nexora.tick-bars.v1", "error": None,
        "attempted_at": "2024-01-06T00:00:00+00:00",
        "completed_at": "2024-01-06T00:00:01+00:00", "updated_at": "2024-01-06T00:00:01+00:00",
    })
    result = audit_historical_tick_archive(
        symbols=["EURUSD"], start_date=FRIDAY, end_date=FRIDAY, timeframes=["1m"],
    )
    assert result["overall_status"] == "BLOCKED"
    assert any(error["code"] == "ORPHANED_BAR_MANIFEST" for error in result["items"][0]["bars"][0]["errors"])

def test_audit_rejects_oversized_or_invalid_scope(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="limited to 31"):
        audit_historical_tick_archive(
            symbols=["EURUSD"], start_date=date(2024, 1, 1), end_date=date(2024, 2, 1),
        )
    with pytest.raises(ValueError, match="Unsupported Forex"):
        audit_historical_tick_archive(
            symbols=["XAUUSD"], start_date=FRIDAY, end_date=FRIDAY,
        )
    with pytest.raises(ValueError, match="Unsupported timeframe"):
        audit_historical_tick_archive(
            symbols=["EURUSD"], start_date=FRIDAY, end_date=FRIDAY, timeframes=["2m"],
        )


def test_complete_tick_and_bar_archive_passes_integrity_audit(tmp_path, monkeypatch):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    _setup(tmp_path, monkeypatch)

    raw_path = tmp_path / "raw_ticks" / "dukascopy_s3" / "EURUSD" / "2024" / "01" / "05_ticks.bi5"
    parquet_path = tmp_path / "ticks" / "provider=dukascopy_s3" / "symbol=EURUSD" / "year=2024" / "month=01" / "day=05" / "part-00000.parquet"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    raw_bytes = b"fixture raw BI5 bytes"
    raw_path.write_bytes(raw_bytes)

    base = int(datetime.combine(FRIDAY, time.min, tzinfo=timezone.utc).timestamp() * 1000)
    rows = []
    for index, bid in enumerate((1.10000, 1.10002, 1.10001)):
        rows.append({
            "provider_id": "dukascopy_s3", "symbol": "EURUSD",
            "normalizer_version": NORMALIZER_VERSION, "price_divisor": 100000,
            "session_date": FRIDAY.isoformat(), "event_ts_ms": base + 1_000 + index * 1_000,
            "bid": bid, "ask": bid + 0.00020,
            "ask_volume_millions": 0.12, "bid_volume_millions": 0.18,
            "record_index": index, "validation_status": "VALID",
        })
    pq.write_table(pa.Table.from_pylist(rows), parquet_path, compression="zstd")
    parquet_hash = hashlib.sha256(parquet_path.read_bytes()).hexdigest()
    upsert_tick_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "session_date": FRIDAY.isoformat(),
        "status": "COMPLETE", "raw_path": str(raw_path.relative_to(tmp_path)),
        "parquet_path": str(parquet_path.relative_to(tmp_path)),
        "raw_sha256": hashlib.sha256(raw_bytes).hexdigest(), "parquet_sha256": parquet_hash,
        "raw_size_bytes": len(raw_bytes), "tick_count": 3, "valid_tick_count": 3,
        "invalid_tick_count": 0, "first_event_ts_ms": rows[0]["event_ts_ms"],
        "last_event_ts_ms": rows[-1]["event_ts_ms"],
        "attempted_at": "2024-01-06T00:00:00+00:00",
        "completed_at": "2024-01-06T00:00:01+00:00", "updated_at": "2024-01-06T00:00:01+00:00",
    })

    built = build_tick_bars_range("EURUSD", FRIDAY, FRIDAY, ["1m"])
    assert built["built"] == 1
    result = audit_historical_tick_archive(
        symbols=["EURUSD"], start_date=FRIDAY, end_date=FRIDAY,
        timeframes=["1m"], verify_checksums=True,
    )
    assert result["overall_status"] == "READY"
    assert result["summary"]["tick_count"] == 3
    assert result["summary"]["bar_count"] == 1
    assert result["items"][0]["tick_metrics"]["maximum_valid_quote_gap_seconds"] == 1.0
    assert result["items"][0]["bars"][0]["metrics"]["tick_count"] == 3


def test_checksum_mismatch_blocks_ready_archive(tmp_path, monkeypatch):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    _setup(tmp_path, monkeypatch)
    raw_path = tmp_path / "raw.bi5"
    parquet_path = tmp_path / "ticks.parquet"
    raw_path.write_bytes(b"raw")
    base = int(datetime.combine(FRIDAY, time.min, tzinfo=timezone.utc).timestamp() * 1000)
    rows = [{
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "normalizer_version": NORMALIZER_VERSION,
        "price_divisor": 100000, "session_date": FRIDAY.isoformat(), "event_ts_ms": base + 1_000,
        "bid": 1.1, "ask": 1.1002, "ask_volume_millions": 0.1, "bid_volume_millions": 0.1,
        "record_index": 0, "validation_status": "VALID",
    }]
    pq.write_table(pa.Table.from_pylist(rows), parquet_path)
    upsert_tick_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "session_date": FRIDAY.isoformat(),
        "status": "COMPLETE", "raw_path": "raw.bi5", "parquet_path": "ticks.parquet",
        "raw_sha256": hashlib.sha256(b"raw").hexdigest(), "parquet_sha256": "0" * 64,
        "raw_size_bytes": 3, "tick_count": 1, "valid_tick_count": 1, "invalid_tick_count": 0,
        "first_event_ts_ms": base + 1_000, "last_event_ts_ms": base + 1_000,
        "attempted_at": "2024-01-06T00:00:00+00:00", "completed_at": "2024-01-06T00:00:01+00:00",
        "updated_at": "2024-01-06T00:00:01+00:00",
    })
    result = audit_historical_tick_archive(
        symbols=["EURUSD"], start_date=FRIDAY, end_date=FRIDAY, timeframes=["1m"],
    )
    assert result["overall_status"] == "BLOCKED"
    assert any(error["code"] == "TICK_PARQUET_INVALID" for error in result["items"][0]["errors"])


def test_quality_api_endpoint_is_registered_and_read_only(client):
    response = client.get("/api/data-ops/quality", params={
        "start_date": "2024-01-06", "end_date": "2024-01-06",
        "symbols": "EURUSD", "timeframes": "1m",
    })
    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "NO_ARCHIVE_DATA"
    assert body["safety"]["network_requests"] == 0
    assert body["safety"]["database_writes"] == 0


def test_quality_api_rejects_unknown_symbol(client):
    response = client.get("/api/data-ops/quality", params={
        "start_date": "2024-01-06", "end_date": "2024-01-06",
        "symbols": "XAUUSD", "timeframes": "1m",
    })
    assert response.status_code == 400
