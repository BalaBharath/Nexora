from datetime import datetime, timedelta, timezone

from apps.api.app.core.database import db_session


def _iso(value):
    return value.astimezone(timezone.utc).isoformat()


def test_fact_revisions_only_appear_after_their_policy_availability(client):
    first = client.post("/api/point-in-time/facts", json={
        "fact_key": "US_CPI_2025_01", "fact_type": "MACRO", "scope": "USD",
        "event_time": "2025-01-15T13:30:00Z", "published_at": "2025-01-15T13:30:00Z",
        "public_available_at": "2025-01-15T13:30:00Z", "source_available_at": "2025-01-15T13:30:00Z",
        "source_id": "calendar_x", "source_name": "calendar_x", "source_revision": "initial",
        "revision": 1, "payload": {"actual": 3.1, "unit": "%"},
    })
    assert first.status_code == 200
    second = client.post("/api/point-in-time/facts", json={
        "fact_key": "US_CPI_2025_01", "fact_type": "MACRO", "scope": "USD",
        "event_time": "2025-01-15T13:30:00Z", "published_at": "2025-01-15T13:30:00Z",
        "public_available_at": "2025-01-16T09:00:00Z", "source_available_at": "2025-01-16T09:00:00Z",
        "source_id": "calendar_x", "source_name": "calendar_x", "source_revision": "revised",
        "revision": 2, "payload": {"actual": 3.2, "unit": "%"},
    })
    assert second.status_code == 200

    early = client.get("/api/point-in-time/facts", params={
        "as_of": "2025-01-15T14:00:00Z", "policy": "PUBLIC_INFORMATION_REPLAY"
    })
    late = client.get("/api/point-in-time/facts", params={
        "as_of": "2025-01-16T10:00:00Z", "policy": "PUBLIC_INFORMATION_REPLAY"
    })
    assert early.status_code == late.status_code == 200
    assert early.json()["items"][0]["revision"] == 1
    assert early.json()["items"][0]["payload"]["actual"] == 3.1
    assert late.json()["items"][0]["revision"] == 2
    assert late.json()["items"][0]["payload"]["actual"] == 3.2

    # The store is append-only: corrections must be new revisions.
    import sqlite3
    with db_session() as conn:
        try:
            conn.execute("UPDATE pit_facts SET payload_json='{}' WHERE fact_key='US_CPI_2025_01'")
            raise AssertionError("Point-in-time facts must reject UPDATE")
        except sqlite3.IntegrityError as exc:
            assert "append-only" in str(exc)
        try:
            conn.execute("DELETE FROM pit_facts WHERE fact_key='US_CPI_2025_01'")
            raise AssertionError("Point-in-time facts must reject DELETE")
        except sqlite3.IntegrityError as exc:
            assert "append-only" in str(exc)


def test_unknown_availability_is_not_in_public_or_source_reconstruction(client):
    response = client.post("/api/point-in-time/facts", json={
        "fact_key": "UNVERIFIED_1", "fact_type": "NEWS", "event_time": "2025-02-01T10:00:00Z",
        "source_id": "manual", "source_name": "manual", "revision": 1,
        "payload": {"headline": "No source publication time"},
    })
    assert response.status_code == 200
    for policy in ("PUBLIC_INFORMATION_REPLAY", "SOURCE_TIMESTAMP_RECONSTRUCTION"):
        result = client.get("/api/point-in-time/facts", params={
            "as_of": "2026-12-31T00:00:00Z", "policy": policy,
        })
        assert result.status_code == 200
        assert result.json()["items"] == []


def test_pit_bar_is_hidden_until_both_bar_close_and_available_time(client):
    csv = ("timestamp,bar_close_time,open,high,low,close,source_available_at,public_available_at\n"
           "2025-01-01T00:00:00Z,2025-01-01T01:00:00Z,1.1,1.2,1.0,1.15,2025-01-01T01:05:00Z,2025-01-01T01:05:00Z\n")
    imported = client.post("/api/point-in-time/bars/import-csv?symbol=EURUSD&timeframe=1h&source_id=feed1&source_name=feed1",
                           files={"file": ("pit.csv", csv, "text/csv")})
    assert imported.status_code == 200, imported.text
    early = client.get("/api/point-in-time/bars", params={
        "symbol": "EURUSD", "timeframe": "1h", "as_of": "2025-01-01T01:04:59Z",
        "policy": "SOURCE_TIMESTAMP_RECONSTRUCTION", "source_name": "feed1",
    })
    available = client.get("/api/point-in-time/bars", params={
        "symbol": "EURUSD", "timeframe": "1h", "as_of": "2025-01-01T01:05:00Z",
        "policy": "SOURCE_TIMESTAMP_RECONSTRUCTION", "source_name": "feed1",
    })
    assert early.status_code == available.status_code == 200
    assert early.json()["bars"] == []
    assert len(available.json()["bars"]) == 1


def test_invalid_pit_csv_does_not_partially_import(client):
    csv = ("timestamp,bar_close_time,open,high,low,close,source_available_at\n"
           "2025-01-01T00:00:00Z,2025-01-01T01:00:00Z,1.1,1.2,1.0,1.15,2025-01-01T01:00:00Z\n"
           "2025-01-01T01:00:00Z,2025-01-01T02:00:00Z,1.1,1.0,1.0,1.15,2025-01-01T02:00:00Z\n")
    imported = client.post("/api/point-in-time/bars/import-csv?symbol=EURUSD&timeframe=1h&source_id=feed1&source_name=feed1",
                           files={"file": ("pit.csv", csv, "text/csv")})
    assert imported.status_code == 400
    with db_session() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM pit_bars").fetchone()["n"]
    assert count == 0


def test_historical_replay_runs_shared_agents_on_each_simulated_bar_close(client):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows = ["timestamp,bar_close_time,open,high,low,close,source_available_at,public_available_at"]
    for index in range(55):
        opened = start + timedelta(hours=index)
        closed = opened + timedelta(hours=1)
        price = 1.1000 + index * 0.0001
        rows.append(f"{_iso(opened)},{_iso(closed)},{price:.5f},{price + 0.0005:.5f},{price - 0.0005:.5f},{price + 0.0001:.5f},{_iso(closed)},{_iso(closed)}")
    imported = client.post("/api/point-in-time/bars/import-csv?symbol=EURUSD&timeframe=1h&source_id=fixture&source_name=fixture",
                           files={"file": ("history.csv", "\n".join(rows), "text/csv")})
    assert imported.status_code == 200, imported.text

    replay = client.post("/api/replay/run", json={
        "symbols": ["EURUSD"], "timeframe": "1h",
        "start_at": _iso(start + timedelta(hours=1)),
        "end_at": _iso(start + timedelta(hours=55)),
        "availability_policy": "SOURCE_TIMESTAMP_RECONSTRUCTION",
        "source_name": "fixture", "max_steps": 100,
    })
    assert replay.status_code == 200, replay.text
    result = replay.json()
    assert result["status"] == "COMPLETED"
    assert result["steps"] == 55
    assert result["no_trade_steps"] >= 0

    steps = client.get(f"/api/replay/sessions/{result['session_id']}/steps?limit=100")
    assert steps.status_code == 200
    assert len(steps.json()["items"]) == 55
    first_step = steps.json()["items"][0]
    assert first_step["simulated_at"] == _iso(start + timedelta(hours=1))
    assert first_step["snapshot_id"]
    assert first_step["trace_id"]

    with db_session() as conn:
        agent = conn.execute("SELECT started_at,input_json FROM agent_runs WHERE run_id IN (SELECT run_id FROM agent_runs) ORDER BY started_at LIMIT 1").fetchone()
    assert agent is not None
    assert "simulation_time" in agent["input_json"]


def test_fact_availability_between_candles_creates_its_own_replay_point(client):
    from apps.api.app.services.historical_replay import _replay_times
    import csv
    import io
    from apps.api.app.services.point_in_time import import_bars_csv, record_fact

    csv_content = ("timestamp,bar_close_time,open,high,low,close,source_available_at\n"
                   "2025-03-01T00:00:00Z,2025-03-01T01:00:00Z,1.1,1.2,1.0,1.15,2025-03-01T01:05:00Z\n")
    import_bars_csv(csv_content.encode(), "EURUSD", "1h", "feed", "feed")
    record_fact(fact_key="event-between-bars", fact_type="NEWS", scope="EURUSD",
                event_time="2025-03-01T01:01:00Z", published_at=None,
                public_available_at=None, source_available_at="2025-03-01T01:03:00Z",
                source_id="news1", source_name="news1", source_revision="r1", revision=1,
                payload={"headline": "A timestamped event"})
    points = _replay_times(["EURUSD"], "1h", "2025-03-01T01:00:00+00:00",
                           "2025-03-01T01:10:00+00:00", "SOURCE_TIMESTAMP_RECONSTRUCTION", "feed", 10)
    assert points == ["2025-03-01T01:03:00+00:00", "2025-03-01T01:05:00+00:00"]


def test_observed_policy_uses_actual_ingest_time_not_event_time(client):
    from datetime import datetime, timedelta, timezone
    created = client.post("/api/point-in-time/facts", json={
        "fact_key": "backfilled-news", "fact_type": "NEWS",
        "event_time": "2020-01-01T00:00:00Z", "source_id": "manual", "source_name": "manual",
        "revision": 1, "payload": {"headline": "Old event imported today"},
    })
    assert created.status_code == 200
    before_ingest = client.get("/api/point-in-time/facts", params={
        "as_of": "2020-01-02T00:00:00Z", "policy": "NEXORA_OBSERVED_REPLAY",
    })
    assert before_ingest.status_code == 200
    assert before_ingest.json()["items"] == []
    after_ingest = client.get("/api/point-in-time/facts", params={
        "as_of": (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat(),
        "policy": "NEXORA_OBSERVED_REPLAY",
    })
    assert after_ingest.status_code == 200
    assert len(after_ingest.json()["items"]) == 1


def test_tick_archive_import_stores_mid_ohlc_and_separate_tick_count(client, monkeypatch):
    from datetime import datetime, timezone
    from apps.api.app.services import tick_bars
    from apps.api.app.services.point_in_time import import_tick_archive_range, read_bars_as_of

    opened = int(datetime(2025, 4, 1, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    closed = opened + 60_000
    monkeypatch.setattr(tick_bars, "read_tick_bars", lambda *args, **kwargs: [{
        "bucket_start_ts_ms": opened, "bucket_end_ts_ms": closed,
        "mid_open": 1.1000, "mid_high": 1.1010, "mid_low": 1.0990, "mid_close": 1.1005,
        "tick_count": 321,
    }])
    result = import_tick_archive_range("EURUSD", "1m", "2025-04-01", "2025-04-01", "dukascopy_s3", 2)
    assert result["rows_inserted"] == 1
    at_close = read_bars_as_of("EURUSD", "1m", "2025-04-01T00:01:01Z", "SOURCE_TIMESTAMP_RECONSTRUCTION", "dukascopy_s3")
    at_available = read_bars_as_of("EURUSD", "1m", "2025-04-01T00:01:02Z", "SOURCE_TIMESTAMP_RECONSTRUCTION", "dukascopy_s3")
    assert at_close == []
    assert len(at_available) == 1
    assert at_available[0]["open"] == 1.1000
    assert at_available[0]["volume"] == 0
    assert at_available[0]["tick_count"] == 321
