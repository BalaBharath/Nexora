import lzma
import struct
from datetime import date, datetime, timezone

import pytest

from apps.api.app.providers.dukascopy_s3 import DukascopyS3Provider
from apps.api.app.services.tick_ingestion import assert_dukascopy_download_enabled
from apps.api.app.services.tick_archive import (
    iter_bi5_daily_ticks,
    point_value_for_symbol,
    write_bi5_parquet,
    get_tick_coverage,
    upsert_tick_day,
)


def make_bi5(records):
    raw = b"".join(struct.pack(">IIIff", *record) for record in records)
    return lzma.compress(raw)


def test_point_value_uses_quote_currency():
    assert point_value_for_symbol("USDJPY") == 1_000
    assert point_value_for_symbol("EURUSD") == 100_000
    with pytest.raises(ValueError):
        point_value_for_symbol("XAUUSD")


def test_daily_decoder_normalizes_utc_prices_and_volume(tmp_path):
    path = tmp_path / "sample.bi5"
    path.write_bytes(make_bi5([
        (1_000, 110_025, 110_000, 0.25, 0.50),
        (2_000, 110_030, 110_010, 0.30, 0.40),
    ]))
    ticks = list(iter_bi5_daily_ticks(path, "EURUSD", date(2024, 1, 15), read_bytes=21))
    midnight_ms = int(datetime(2024, 1, 15, tzinfo=timezone.utc).timestamp() * 1000)
    assert len(ticks) == 2
    assert ticks[0]["event_ts_ms"] == midnight_ms + 1_000
    assert ticks[0]["bid"] == pytest.approx(1.1)
    assert ticks[0]["ask"] == pytest.approx(1.10025)
    assert ticks[0]["ask_volume_millions"] == pytest.approx(0.25)
    assert ticks[0]["bid_volume_millions"] == pytest.approx(0.50)
    assert ticks[0]["validation_status"] == "VALID"


def test_decoder_flags_crossed_quote_without_silently_dropping_it(tmp_path):
    path = tmp_path / "crossed.bi5"
    path.write_bytes(make_bi5([(10, 110_000, 110_010, 0.1, 0.1)]))
    ticks = list(iter_bi5_daily_ticks(path, "EURUSD", date(2024, 1, 15)))
    assert len(ticks) == 1
    assert ticks[0]["validation_status"] == "INVALID_CROSSED_QUOTE"


def test_decoder_rejects_truncated_record(tmp_path):
    path = tmp_path / "broken.bi5"
    path.write_bytes(lzma.compress(b"not-a-twenty-byte-record"))
    with pytest.raises(ValueError, match="trailing byte"):
        list(iter_bi5_daily_ticks(path, "EURUSD", date(2024, 1, 15)))


def test_parquet_writer_streams_and_preserves_invalid_rows(tmp_path):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    raw = tmp_path / "day.bi5"
    raw.write_bytes(make_bi5([
        (1_000, 110_025, 110_000, 0.25, 0.50),
        (2_000, 109_900, 110_000, 0.30, 0.40),
    ]))
    output = tmp_path / "ticks.parquet"
    result = write_bi5_parquet(raw, output, "EURUSD", date(2024, 1, 15), batch_rows=1)
    table = pq.read_table(output)
    assert result["tick_count"] == 2
    assert result["valid_tick_count"] == 1
    assert result["invalid_tick_count"] == 1
    assert table.num_rows == 2
    assert table.column("validation_status").to_pylist() == ["VALID", "INVALID_CROSSED_QUOTE"]
    assert "ask_volume_millions" in table.column_names


def test_tick_coverage_manifest_is_upserted_and_registry_scoped(client):
    upsert_tick_day({
        "provider_id": "dukascopy_s3", "symbol": "EURUSD", "session_date": "2024-01-15",
        "status": "COMPLETE", "s3_key": "EURUSD/2024/00/15_ticks.bi5",
        "raw_path": "raw_ticks/sample.bi5", "parquet_path": "ticks/sample.parquet",
        "raw_sha256": "a" * 64, "parquet_sha256": "b" * 64, "raw_size_bytes": 100,
        "tick_count": 10, "valid_tick_count": 9, "invalid_tick_count": 1,
        "first_event_ts_ms": 1705276800000, "last_event_ts_ms": 1705363199000,
        "etag": "test-etag", "error": None, "attempted_at": "2024-01-16T00:00:00+00:00",
        "completed_at": "2024-01-16T00:00:01+00:00", "updated_at": "2024-01-16T00:00:01+00:00",
    })
    result = get_tick_coverage()
    assert len(result["items"]) == 7
    eur = next(item for item in result["items"] if item["symbol"] == "EURUSD")
    assert eur["days_with_ticks"] == 1
    assert eur["tick_count"] == 10
    assert eur["invalid_tick_count"] == 1
    assert result["summary"]["symbols_with_ticks"] == 1


def test_tick_coverage_endpoint_and_provider_status(client):
    response = client.get("/api/ticks/coverage")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 7
    status = client.get("/api/ticks/provider-status").json()
    assert status["connected"] is False
    assert status["real_execution"] is False


class FakeBody:
    def __init__(self, payload):
        self.payload = payload

    def iter_chunks(self, chunk_size):
        for offset in range(0, len(self.payload), max(1, chunk_size // 2)):
            yield self.payload[offset:offset + max(1, chunk_size // 2)]

    def close(self):
        pass


class FakeS3Client:
    def __init__(self, payload):
        self.payload = payload
        self.kwargs = None

    def get_object(self, **kwargs):
        self.kwargs = kwargs
        return {"Body": FakeBody(self.payload), "ETag": '"sample-etag"'}


def test_s3_key_uses_zero_indexed_month_and_daily_object():
    provider = DukascopyS3Provider()
    assert provider.object_key("EURUSD", date(2024, 1, 15)) == "EURUSD/2024/00/15_ticks.bi5"
    assert provider.object_key("USDJPY", date(2024, 12, 3)) == "USDJPY/2024/11/03_ticks.bi5"


def test_s3_download_sets_requester_pays_and_commits_atomically(tmp_path):
    import hashlib
    payload = b"example-daily-bi5-payload"
    provider = DukascopyS3Provider()
    fake = FakeS3Client(payload)
    provider._client = fake
    target = tmp_path / "EURUSD" / "15_ticks.bi5"
    result = provider.download_daily_file("EURUSD", date(2024, 1, 15), target)
    assert fake.kwargs["RequestPayer"] == "requester"
    assert fake.kwargs["Key"] == "EURUSD/2024/00/15_ticks.bi5"
    assert target.read_bytes() == payload
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()
    assert result["etag"] == "sample-etag"
    assert not target.with_suffix(".bi5.part").exists()


def test_download_gate_is_closed_by_default(monkeypatch):
    from apps.api.app.core import config
    monkeypatch.setattr(config, "DUKASCOPY_S3_ENABLED", False)
    monkeypatch.setattr(config, "DUKASCOPY_DATA_TERMS_CONFIRMED", False)
    with pytest.raises(RuntimeError, match="disabled"):
        assert_dukascopy_download_enabled()
