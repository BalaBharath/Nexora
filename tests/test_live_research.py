"""Regression tests for live tick capture, completed bars and paper-only fills."""
import sqlite3
from datetime import datetime, timezone

import pytest

from apps.api.app.core import config
from apps.api.app.core.database import db_session
from apps.api.app.services import live_paper, live_tick_bars, live_tick_recorder
from apps.api.app.services.live_market_data import live_market_service
from apps.api.app.providers.mt5_live import MetaTrader5QuoteProvider


class FakeTickProvider:
    provider_id = "mt5_broker_terminal"

    def __init__(self):
        self.rows = {}

    def read_ticks_from(self, source_symbol, from_ms, count):
        symbol = next(k for k, v in config.MT5_SYMBOL_MAP.items() if v == source_symbol)
        return [x for x in self.rows.get(symbol, []) if x["event_ts_ms"] >= from_ms][:count]


def _tick(symbol, event_ms, bid=1.1000, ask=1.1002, flags=6):
    source_ms = event_ms + int(config.MT5_SERVER_UTC_OFFSET_HOURS * 3_600_000)
    return {
        "source_event_ts_ms": source_ms,
        "source_event_time": datetime.fromtimestamp(source_ms / 1000, timezone.utc).isoformat(),
        "server_utc_offset_seconds": int(config.MT5_SERVER_UTC_OFFSET_HOURS * 3600),
        "event_ts_ms": event_ms,
        "event_time": datetime.fromtimestamp(event_ms / 1000, timezone.utc).isoformat(),
        "bid": bid, "ask": ask, "last": 0.0, "volume": 0.0,
        "volume_real": 0.0, "flags": flags, "age_seconds": 0.1,
        "quality_status": "VALID",
    }


@pytest.fixture
def fake_live_recorder(client, monkeypatch):
    live_tick_recorder.live_tick_recorder.stop()
    fake = FakeTickProvider()
    live_market_service._provider = fake
    live_market_service._connected_at = datetime.now(timezone.utc).isoformat()
    live_market_service._broker_label = "Test MT5"
    monkeypatch.setattr(config, "MT5_LIVE_DATA_ENABLED", True)
    monkeypatch.setattr(config, "MT5_DATA_TERMS_CONFIRMED", True)
    monkeypatch.setattr(config, "MT5_TICK_BOOTSTRAP_SECONDS", 600)
    yield fake
    live_tick_recorder.live_tick_recorder.stop()
    live_market_service._provider = None
    live_market_service._connected_at = None
    live_market_service._broker_label = ""


def test_recorder_persists_ticks_and_deduplicates(fake_live_recorder, monkeypatch):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    rows = [_tick("EURUSD", now - 2000), _tick("EURUSD", now - 1000, 1.1001, 1.1003)]
    fake_live_recorder.rows["EURUSD"] = rows
    result = live_tick_recorder.live_tick_recorder.poll_once()
    assert result["inserted_ticks"] == 2
    again = live_tick_recorder.live_tick_recorder.poll_once()
    assert again["inserted_ticks"] == 0
    with db_session() as conn:
        saved = conn.execute("SELECT COUNT(*) n FROM live_ticks WHERE symbol='EURUSD'").fetchone()["n"]
    assert saved == 2
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with db_session() as conn:
            conn.execute("UPDATE live_ticks SET bid=0 WHERE symbol='EURUSD'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with db_session() as conn:
            conn.execute("DELETE FROM live_ticks WHERE symbol='EURUSD'")



def test_recorder_watermarks_are_scoped_to_broker_source(fake_live_recorder):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    # A different server's future watermark must not block a new server's
    # first bootstrap request or hide its recent ticks.
    live_tick_recorder.live_tick_recorder._ensure_schema()
    with db_session() as conn:
        conn.execute(
            """INSERT INTO live_tick_recorder_state
               (provider_id,broker_label,symbol,last_event_ts_ms)
               VALUES(?,?,?,?)""",
            ("mt5_broker_terminal", "Test MT5", "EURUSD", now + 3_600_000),
        )
    live_market_service._broker_label = "Switched MT5"
    fake_live_recorder.rows["EURUSD"] = [_tick("EURUSD", now - 1000)]
    result = live_tick_recorder.live_tick_recorder.poll_once()
    assert result["inserted_ticks"] == 1
    with db_session() as conn:
        row = conn.execute(
            "SELECT broker_label FROM live_ticks WHERE symbol='EURUSD' ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
    assert row["broker_label"] == "Switched MT5"

def test_live_bars_are_completed_midpoint_ohlc_and_append_only(fake_live_recorder):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    # Build a fully completed minute bucket in recent history.
    bucket = ((now - 180_000) // 60_000) * 60_000
    rows = [
        _tick("EURUSD", bucket + 1000, 1.1000, 1.1002),
        _tick("EURUSD", bucket + 2000, 1.1010, 1.1012),
        _tick("EURUSD", bucket + 3000, 1.0990, 1.0992),
    ]
    fake_live_recorder.rows["EURUSD"] = rows
    live_tick_recorder.live_tick_recorder._ensure_schema()
    with db_session() as conn:
        conn.execute(
            "INSERT INTO live_tick_recorder_state(provider_id,broker_label,symbol,last_event_ts_ms) VALUES(?,?,?,?)",
            ("mt5_broker_terminal", "Test MT5", "EURUSD", bucket),
        )
    live_tick_recorder.live_tick_recorder.poll_once()
    result = live_tick_bars.live_tick_bar_service.build_bars("1m", 10)
    assert result["inserted_bars"] + result["unchanged_bars"] + result["revised_bars"] >= 1
    bars = live_tick_bars.live_tick_bar_service.list_bars("EURUSD", "1m", 10)
    target = next(x for x in bars if x["bar_open_ms"] == bucket)
    assert target["open"] == pytest.approx(1.1001)
    assert target["high"] == pytest.approx(1.1011)
    assert target["low"] == pytest.approx(1.0991)
    assert target["close"] == pytest.approx(1.0991)
    assert target["tick_count"] == 3

    # A late-arriving tick inside an already completed bar appends revision 2.
    late = _tick("EURUSD", bucket + 4000, 1.1020, 1.1022)
    fake_live_recorder.rows["EURUSD"].append(late)
    live_tick_recorder.live_tick_recorder.poll_once()
    live_tick_bars.live_tick_bar_service.build_bars("1m", 10)
    revised = live_tick_bars.live_tick_bar_service.list_bars("EURUSD", "1m", 10)
    newest = next(x for x in revised if x["bar_open_ms"] == bucket)
    assert newest["revision"] == 2
    assert newest["tick_count"] == 4
    assert newest["high"] == pytest.approx(1.1021)
    with db_session() as conn:
        revisions = conn.execute(
            "SELECT COUNT(*) n FROM live_tick_bars WHERE symbol='EURUSD' AND timeframe='1m' AND bar_open_ms=?",
            (bucket,),
        ).fetchone()["n"]
    assert revisions == 2
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with db_session() as conn:
            conn.execute("UPDATE live_tick_bars SET close=0 WHERE symbol='EURUSD'")


def test_live_bars_do_not_blend_different_brokers(client, fake_live_recorder):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    bucket = ((now - 120_000) // 60_000) * 60_000
    live_tick_recorder.live_tick_recorder._ensure_schema()
    with db_session() as conn:
        for broker, bid, ask in (("Broker A", 1.1000, 1.1002), ("Broker B", 1.2000, 1.2002)):
            tick = _tick("EURUSD", bucket + 1000, bid, ask)
            conn.execute(
                """INSERT INTO live_ticks
                   (tick_id,tick_hash,provider_id,broker_label,symbol,source_symbol,
                    source_event_ts_ms,source_event_time,server_utc_offset_seconds,event_ts_ms,
                    event_time,observed_at,bid,ask,last,volume,volume_real,flags,quality_status)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (f"id-{broker}", f"hash-{broker}", "mt5_broker_terminal", broker,
                 "EURUSD", "EURUSD", tick["source_event_ts_ms"], tick["source_event_time"],
                 tick["server_utc_offset_seconds"], tick["event_ts_ms"], tick["event_time"],
                 datetime.now(timezone.utc).isoformat(), bid, ask, 0.0, 0.0, 0.0, 6, "VALID"),
            )
    live_tick_bars.live_tick_bar_service.build_bars("1m", 10)
    bars = live_tick_bars.live_tick_bar_service.list_bars("EURUSD", "1m", 10)
    same_bucket = [x for x in bars if x["bar_open_ms"] == bucket]
    assert {x["broker_label"] for x in same_bucket} == {"Broker A", "Broker B"}
    assert {round(x["open"], 5) for x in same_bucket} == {1.1001, 1.2001}


def test_live_paper_entry_and_exit_use_correct_quote_sides(fake_live_recorder):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    fake_live_recorder.rows["EURUSD"] = [_tick("EURUSD", now - 1000, 1.1000, 1.1002)]
    live_tick_recorder.live_tick_recorder.poll_once()
    opened = live_paper.create_live_paper_order(
        symbol="EURUSD", side="LONG", quantity_units=10_000,
        slippage_bps=0, commission_bps_per_side=0,
        idempotency_key="entry-test-0001",
    )
    assert opened["position"]["entry_price"] == pytest.approx(1.1002)
    position_id = opened["position"]["position_id"]
    assert opened["position"]["broker_label"] == "Test MT5"
    # Append a newer bid/ask quote so the exit is marked on the bid side.
    now2 = int(datetime.now(timezone.utc).timestamp() * 1000)
    fake_live_recorder.rows["EURUSD"].append(_tick("EURUSD", now2, 1.1010, 1.1012))
    live_tick_recorder.live_tick_recorder.poll_once()
    # A later observation from a different broker must not become the exit source.
    source_tick = _tick("EURUSD", now2, 1.5000, 1.5002)
    with db_session() as conn:
        conn.execute(
            """INSERT INTO live_ticks
               (tick_id,tick_hash,provider_id,broker_label,symbol,source_symbol,
                source_event_ts_ms,source_event_time,server_utc_offset_seconds,event_ts_ms,
                event_time,observed_at,bid,ask,last,volume,volume_real,flags,quality_status)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("other-broker-tick", "other-broker-hash", "mt5_broker_terminal", "Other MT5",
             "EURUSD", "EURUSD", source_tick["source_event_ts_ms"], source_tick["source_event_time"],
             source_tick["server_utc_offset_seconds"], source_tick["event_ts_ms"], source_tick["event_time"],
             datetime.now(timezone.utc).isoformat(), 1.5000, 1.5002, 0.0, 0.0, 0.0, 6, "VALID"),
        )
    closed = live_paper.close_live_paper_position(
        position_id=position_id, slippage_bps=0, commission_bps_per_side=0,
        idempotency_key="exit-test-0001",
    )
    assert closed["fill"]["fill_price"] == pytest.approx(1.1010)
    assert closed["fill"]["broker_label"] == "Test MT5"
    assert closed["fill"]["gross_pnl"] == pytest.approx(8.0)
    assert closed["fill"]["net_pnl"] == pytest.approx(8.0)
    replay = live_paper.close_live_paper_position(
        position_id=position_id, slippage_bps=0, commission_bps_per_side=0,
        idempotency_key="exit-test-0001",
    )
    assert replay["replayed"] is True
    with pytest.raises(ValueError, match="different close assumptions"):
        live_paper.close_live_paper_position(
            position_id=position_id, slippage_bps=2, commission_bps_per_side=0,
            idempotency_key="exit-test-0001",
        )



def test_paper_entry_prefers_currently_connected_broker_source(fake_live_recorder):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    fake_live_recorder.rows["EURUSD"] = [_tick("EURUSD", now - 1000, 1.1000, 1.1002)]
    live_tick_recorder.live_tick_recorder.poll_once()
    # This other source has a later observation timestamp, but is not the
    # currently connected terminal. It must not be selected for a new entry.
    other = _tick("EURUSD", now, 1.5000, 1.5002)
    with db_session() as conn:
        conn.execute(
            """INSERT INTO live_ticks
               (tick_id,tick_hash,provider_id,broker_label,symbol,source_symbol,
                source_event_ts_ms,source_event_time,server_utc_offset_seconds,event_ts_ms,
                event_time,observed_at,bid,ask,last,volume,volume_real,flags,quality_status)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("foreign-source-tick", "foreign-source-hash", "mt5_broker_terminal", "Other MT5",
             "EURUSD", "EURUSD", other["source_event_ts_ms"], other["source_event_time"],
             other["server_utc_offset_seconds"], other["event_ts_ms"], other["event_time"],
             datetime.now(timezone.utc).isoformat(), 1.5000, 1.5002, 0.0, 0.0, 0.0, 6, "VALID"),
        )
    opened = live_paper.create_live_paper_order(
        symbol="EURUSD", side="LONG", quantity_units=1000,
        slippage_bps=0, commission_bps_per_side=0,
        idempotency_key="current-source-entry",
    )
    assert opened["position"]["broker_label"] == "Test MT5"
    assert opened["position"]["entry_price"] == pytest.approx(1.1002)


def test_paper_slippage_and_commission_are_applied_adversely(fake_live_recorder):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    fake_live_recorder.rows["EURUSD"] = [_tick("EURUSD", now - 1000, 1.1000, 1.1002)]
    live_tick_recorder.live_tick_recorder.poll_once()
    result = live_paper.create_live_paper_order(
        symbol="EURUSD", side="LONG", quantity_units=10_000,
        slippage_bps=10, commission_bps_per_side=2,
        idempotency_key="cost-model-entry-01",
    )
    reference = 1.1002
    expected_fill = reference * 1.001
    expected_fee = 10_000 * expected_fill * 0.0002
    assert result["position"]["entry_price"] == pytest.approx(expected_fill)
    assert result["position"]["entry_commission"] == pytest.approx(expected_fee)
    assert result["simulated"] is True
    assert result["live_trading_enabled"] is False
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with db_session() as conn:
            conn.execute("UPDATE live_paper_fills SET commission=0 WHERE fill_type='ENTRY'")

def test_paper_order_idempotency_and_quote_staleness(fake_live_recorder, monkeypatch):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    fake_live_recorder.rows["EURUSD"] = [_tick("EURUSD", now - 5000)]
    live_tick_recorder.live_tick_recorder.poll_once()
    args = dict(symbol="EURUSD",side="SHORT",quantity_units=1000,slippage_bps=1,
                commission_bps_per_side=0,idempotency_key="same-entry-key")
    first = live_paper.create_live_paper_order(**args)
    replay = live_paper.create_live_paper_order(**args)
    assert first["order"]["order_id"] == replay["order"]["order_id"]
    assert replay["replayed"] is True
    with pytest.raises(ValueError, match="different order parameters"):
        live_paper.create_live_paper_order(**{**args,"quantity_units":2000})
    monkeypatch.setattr(config,"MT5_MAX_QUOTE_AGE_SECONDS",1)
    with pytest.raises(ValueError, match="stale"):
        live_paper.create_live_paper_order(**{**args,"idempotency_key":"stale-entry-key"})


def test_mt5_tick_history_reader_uses_utc_cursor_and_preserves_raw_time(monkeypatch):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    source_ms = now_ms + int(config.MT5_SERVER_UTC_OFFSET_HOURS * 3_600_000)

    class FakeTerminal:
        COPY_TICKS_INFO = 1
        def __init__(self):
            self.query = None
        def initialize(self): return True
        def terminal_info(self):
            return type("TerminalInfo", (), {"connected": True, "name": "Fake", "company": "Fake"})()
        def version(self): return (5, 0, 6231)
        def symbol_select(self, symbol, enabled): return True
        def copy_ticks_from(self, symbol, date_from, count, flags):
            self.query = (symbol, date_from, count, flags)
            return [{"time_msc": source_ms, "time": source_ms // 1000,
                     "bid": 1.1, "ask": 1.1002, "last": 0.0,
                     "volume": 0.0, "volume_real": 0.0, "flags": 6}]
        def last_error(self): return (0, "OK")
        def shutdown(self): pass

    monkeypatch.setattr("apps.api.app.providers.mt5_live.sys.platform", "win32")
    fake = FakeTerminal()
    provider = MetaTrader5QuoteProvider(
        symbol_map=config.MT5_SYMBOL_MAP,
        server_utc_offset_hours=config.MT5_SERVER_UTC_OFFSET_HOURS,
        mt5_module=fake,
    )
    provider.connect()
    rows = provider.read_ticks_from("EURUSD", now_ms - 1000, 50)
    provider.disconnect()
    assert fake.query[1].tzinfo is not None
    assert fake.query[1].utcoffset().total_seconds() == 0
    # Cursor is normalized UTC internally; convert it back to MT5's raw
    # timestamp domain before passing a UTC-aware datetime to copy_ticks_from.
    expected_source_cursor = now_ms - 1000 + int(config.MT5_SERVER_UTC_OFFSET_HOURS * 3_600_000)
    assert round(fake.query[1].timestamp() * 1000) == expected_source_cursor
    assert fake.query[2] == 50
    assert len(rows) == 1
    assert rows[0]["source_event_ts_ms"] == source_ms
    assert rows[0]["event_ts_ms"] == now_ms


def test_recorder_and_paper_routes_are_wired(client, fake_live_recorder):
    initial_status = client.get("/api/live-market/recorder/status")
    assert initial_status.status_code == 200
    assert len(initial_status.json()["items"]) == 7
    assert {row["feed_state"] for row in initial_status.json()["items"]} == {"NO_DATA"}
    assert client.get("/api/live-market/bars?timeframe=1m").status_code == 200
    assert client.get("/api/live-market/paper/state").status_code == 200
    assert client.post("/api/live-market/bars/build", json={"timeframe":"3m"}).status_code == 422
    started = client.post("/api/live-market/recorder/start")
    assert started.status_code == 200, started.text
    assert started.json()["running"] is True
    stopped = client.post("/api/live-market/recorder/stop")
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["running"] is False
