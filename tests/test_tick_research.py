import hashlib
import lzma
import struct
from datetime import date, datetime, timezone

import pytest

pa = pytest.importorskip("pyarrow")
import pyarrow.parquet as pq

from apps.api.app.core import config, database
from apps.api.app.core.database import init_db
from apps.api.app.services.tick_archive import iter_bi5_daily_ticks, upsert_tick_day
from apps.api.app.services.tick_bars import (
    AGGREGATION_VERSION,
    aggregate_tick_day,
    build_tick_bars_range,
    get_tick_bar_coverage,
    read_tick_bars,
    upsert_tick_bar_day,
    tick_bar_path,
)
from apps.api.app.services.tick_research import _quote_fill, run_tick_bar_backtest

DAY = date(2024, 1, 15)


def _utc_midnight_ms(day=DAY):
    return int(datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc).timestamp() * 1000)


def _tick_rows(count=80):
    base = _utc_midnight_ms()
    rows = []
    price = 1.1000
    for index in range(count):
        # A deterministic alternating movement produces realistic bid/ask shape,
        # while keeping all source timestamps strictly increasing.
        price += 0.00002 if (index // 9) % 2 == 0 else -0.000015
        rows.append({
            "provider_id": "dukascopy_s3",
            "symbol": "EURUSD",
            "normalizer_version": "nexora.tick.v2",
            "price_divisor": 100000,
            "session_date": DAY.isoformat(),
            "event_ts_ms": base + index * 60_000 + 1_000,
            "bid": price,
            "ask": price + 0.0002,
            "ask_volume_millions": 0.12,
            "bid_volume_millions": 0.18,
            "record_index": index,
            "validation_status": "VALID",
        })
    return rows


def _setup_temp_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "quant_local.sqlite3")
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "quant_local.sqlite3")
    init_db()


def _write_source_ticks(tmp_path, monkeypatch, rows=None):
    _setup_temp_archive(tmp_path, monkeypatch)
    rows = rows or _tick_rows()
    source = tmp_path / "ticks" / "provider=dukascopy_s3" / "symbol=EURUSD" / "year=2024" / "month=01" / "day=15" / "part-00000.parquet"
    source.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), source, compression="zstd")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    upsert_tick_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "session_date": DAY.isoformat(),
        "status": "COMPLETE", "s3_key": "EURUSD/2024/00/15_ticks.bi5",
        "raw_path": "raw_ticks/sample.bi5", "parquet_path": str(source.relative_to(tmp_path)),
        "raw_sha256": "a" * 64, "parquet_sha256": source_hash, "raw_size_bytes": 100,
        "tick_count": len(rows), "valid_tick_count": sum(r["validation_status"] == "VALID" for r in rows),
        "invalid_tick_count": sum(r["validation_status"] != "VALID" for r in rows),
        "first_event_ts_ms": rows[0]["event_ts_ms"], "last_event_ts_ms": rows[-1]["event_ts_ms"],
        "etag": "fixture", "error": None, "attempted_at": "2024-01-16T00:00:00+00:00",
        "completed_at": "2024-01-16T00:00:01+00:00", "updated_at": "2024-01-16T00:00:01+00:00",
    })
    return source


def test_normalizer_keeps_timestamp_watermark_monotonic_and_flags_duplicate(tmp_path):
    raw = tmp_path / "watermark.bi5"
    source_records = [
        (1_000, 110_025, 110_000, 0.1, 0.2),
        (900, 110_026, 110_001, 0.1, 0.2),
        (950, 110_027, 110_002, 0.1, 0.2),
        (1_000, 110_025, 110_000, 0.1, 0.2),  # exact non-consecutive duplicate is valid after timestamp recovers
        (1_100, 110_030, 110_010, 0.1, 0.2),
        (1_100, 110_030, 110_010, 0.1, 0.2),  # consecutive exact duplicate
    ]
    raw.write_bytes(lzma.compress(b"".join(struct.pack(">IIIff", *item) for item in source_records)))
    result = list(iter_bi5_daily_ticks(raw, "EURUSD", DAY, read_bytes=23))
    assert [item["validation_status"] for item in result] == [
        "VALID", "OUT_OF_ORDER", "OUT_OF_ORDER", "VALID", "VALID", "DUPLICATE_RECORD"
    ]


def test_out_of_day_timestamp_does_not_poison_ordering_watermark(tmp_path):
    raw = tmp_path / "invalid-timestamp.bi5"
    records = [
        (1_000, 110_025, 110_000, 0.1, 0.2),
        (86_400_000, 110_026, 110_001, 0.1, 0.2),  # outside the UTC day
        (2_000, 110_027, 110_002, 0.1, 0.2),
    ]
    raw.write_bytes(lzma.compress(b"".join(struct.pack(">IIIff", *item) for item in records)))
    result = list(iter_bi5_daily_ticks(raw, "EURUSD", DAY, read_bytes=25))
    assert [item["validation_status"] for item in result] == [
        "VALID", "INVALID_TIMESTAMP", "VALID"
    ]


def test_daily_backtest_window_can_exceed_one_aggregation_batch():
    from apps.api.app.services.tick_bars import MAX_RANGE_DAYS, MAX_RESEARCH_RANGE_DAYS
    assert MAX_RESEARCH_RANGE_DAYS > MAX_RANGE_DAYS
    assert MAX_RESEARCH_RANGE_DAYS >= 60


def test_tick_bar_aggregator_builds_bid_ask_mid_and_spread_ohlc(tmp_path):
    rows = _tick_rows(3)
    rows[0]["event_ts_ms"] = _utc_midnight_ms() + 1_000
    rows[1]["event_ts_ms"] = _utc_midnight_ms() + 10_000
    rows[2]["event_ts_ms"] = _utc_midnight_ms() + 61_000
    rows.append({**rows[2], "event_ts_ms": _utc_midnight_ms() + 62_000,
                 "bid": 1.1010, "ask": 1.1009, "record_index": 3,
                 "validation_status": "INVALID_CROSSED_QUOTE"})
    path = tmp_path / "input.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path)
    result = aggregate_tick_day(path, "dukascopy_s3", "EURUSD", "1m", DAY)
    assert len(result) == 2
    assert result[0]["tick_count"] == 2
    assert result[0]["bid_open"] == pytest.approx(rows[0]["bid"])
    assert result[0]["bid_high"] == pytest.approx(rows[1]["bid"])
    assert result[0]["ask_close"] == pytest.approx(rows[1]["ask"])
    assert result[0]["mid_open"] == pytest.approx((rows[0]["bid"] + rows[0]["ask"]) / 2)
    assert result[0]["spread_mean"] == pytest.approx(0.0002)
    assert result[1]["tick_count"] == 1
    assert result[1]["bucket_start_ts_ms"] == _utc_midnight_ms() + 60_000


def test_tick_bar_build_is_idempotent_and_coverage_is_pair_timeframe_scoped(tmp_path, monkeypatch):
    _write_source_ticks(tmp_path, monkeypatch)
    first = build_tick_bars_range("EURUSD", DAY, DAY, ["1m", "5m"])
    second = build_tick_bars_range("EURUSD", DAY, DAY, ["1m", "5m"])
    assert first["built"] == 2
    assert second["skipped"] == 2
    coverage = get_tick_bar_coverage()
    assert len(coverage["items"]) == 49
    item = next(row for row in coverage["items"] if row["symbol"] == "EURUSD" and row["timeframe"] == "1m")
    assert item["bar_count"] == 80
    assert item["days_with_bars"] == 1
    assert item["first_date"] == DAY.isoformat()
    assert item["last_date"] == DAY.isoformat()
    assert coverage["aggregation_version"] == AGGREGATION_VERSION
    assert len(read_tick_bars("EURUSD", "1m", DAY, DAY, limit=500)) == 80


def test_tick_bar_coverage_never_mixes_provider_sources(tmp_path, monkeypatch):
    _setup_temp_archive(tmp_path, monkeypatch)
    for provider_id, bar_count in (("dukascopy_s3", 7), ("broker_demo", 11)):
        upsert_tick_bar_day({
            "provider_id": provider_id, "symbol": "EURUSD", "timeframe": "1m",
            "session_date": DAY.isoformat(), "status": "COMPLETE",
            "source_parquet_sha256": "a" * 64, "parquet_path": "unused.parquet",
            "parquet_sha256": "b" * 64, "tick_count": bar_count * 2,
            "bar_count": bar_count, "first_bucket_ts_ms": _utc_midnight_ms(),
            "last_bucket_ts_ms": _utc_midnight_ms() + (bar_count - 1) * 60_000,
            "aggregation_version": AGGREGATION_VERSION, "error": None,
            "attempted_at": "2024-01-16T00:00:00+00:00",
            "completed_at": "2024-01-16T00:00:01+00:00",
            "updated_at": "2024-01-16T00:00:01+00:00",
        })
    dukascopy = get_tick_bar_coverage("dukascopy_s3")
    broker = get_tick_bar_coverage("broker_demo")
    d_item = next(item for item in dukascopy["items"] if item["symbol"] == "EURUSD" and item["timeframe"] == "1m")
    b_item = next(item for item in broker["items"] if item["symbol"] == "EURUSD" and item["timeframe"] == "1m")
    assert dukascopy["provider_id"] == "dukascopy_s3"
    assert broker["provider_id"] == "broker_demo"
    assert d_item["bar_count"] == 7
    assert b_item["bar_count"] == 11


def test_tick_research_read_window_supports_daily_history(tmp_path, monkeypatch):
    _setup_temp_archive(tmp_path, monkeypatch)
    result = read_tick_bars("EURUSD", "1d", DAY, date(2024, 3, 15), limit=500)
    assert result == []


def test_tick_backtest_uses_ask_for_long_entry_and_bid_for_long_exit(tmp_path, monkeypatch):
    _write_source_ticks(tmp_path, monkeypatch)
    build_tick_bars_range("EURUSD", DAY, DAY, ["1m"])
    bars = read_tick_bars("EURUSD", "1m", DAY, DAY, limit=500)
    assert _quote_fill(1, "entry", bars[0], 0.0) == pytest.approx(bars[0]["ask_open"])
    assert _quote_fill(1, "exit", bars[0], 0.0) == pytest.approx(bars[0]["bid_open"])
    assert _quote_fill(-1, "entry", bars[0], 0.0) == pytest.approx(bars[0]["bid_open"])
    assert _quote_fill(-1, "exit", bars[0], 0.0) == pytest.approx(bars[0]["ask_open"])
    result = run_tick_bar_backtest("EURUSD", "1m", "ema_trend", DAY, DAY)
    assert result["mode"] == "TICK_DERIVED_QUOTE_SIDE_RESEARCH"
    assert result["bars"] == 80
    assert "previous completed mid-price bar" in result["execution_model"]
    assert result["average_observed_spread_bps"] > 0


def test_tick_backtest_refuses_silent_bar_truncation(tmp_path, monkeypatch):
    _write_source_ticks(tmp_path, monkeypatch)
    build_tick_bars_range("EURUSD", DAY, DAY, ["1m"])
    from apps.api.app.services.tick_bars import read_tick_bars
    with pytest.raises(ValueError, match="above the safe limit"):
        read_tick_bars("EURUSD", "1m", DAY, DAY, limit=20, require_complete=True)


def test_tick_research_api_coverage_and_backtest_validation(client):
    response = client.get("/api/tick-research/coverage")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 49
    invalid = client.post("/api/tick-research/backtests", json={
        "symbol": "XAUUSD", "timeframe": "1m", "start_date": "2024-01-15", "end_date": "2024-01-15",
    })
    assert invalid.status_code == 400


def test_tick_derived_bars_endpoint_returns_empty_before_archive(client):
    response = client.get("/api/tick-research/bars", params={
        "symbol": "EURUSD", "timeframe": "1m", "start_date": "2024-01-15", "end_date": "2024-01-15",
    })
    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert response.json()["timezone"] == "UTC"
