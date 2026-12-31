import sqlite3
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from apps.api.app.core import config
from apps.api.app.core.database import db_session
from apps.api.app.providers.mt5_live import MetaTrader5QuoteProvider
from apps.api.app.services import live_market_data


class FakeProvider:
    provider_id = "mt5_broker_terminal"

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.closed = False

    def connect(self):
        return {"name": "MetaTrader 5", "company": "Fixture Broker", "version": [5, 0, 0]}

    def snapshot(self):
        return [
            {
                "symbol": symbol,
                "source_symbol": self.kwargs["symbol_map"][symbol],
                "event_ts_ms": 1_735_689_600_000,
                "source_event_ts_ms": 1_735_696_800_000,
                "server_utc_offset_seconds": 7200,
                "event_time": "2025-01-01T00:00:00+00:00",
                "bid": 1.1,
                "ask": 1.1002,
                "last": 0.0,
                "volume": 0.0,
                "volume_real": 0.0,
                "flags": 2,
                "digits": 5,
                "point": 0.00001,
                "spread": 0.0002,
                "spread_points": 20.0,
                "age_seconds": 0.1,
                "quality_status": "VALID",
                "error": None,
            }
            for symbol in config.MT5_SYMBOL_MAP
        ]

    def disconnect(self):
        self.closed = True


@pytest.fixture
def fake_mt5_bridge(client, monkeypatch):
    live_market_data.live_market_service.reset_for_tests()
    fake = FakeProvider(symbol_map=config.MT5_SYMBOL_MAP)
    monkeypatch.setattr(config, "MT5_LIVE_DATA_ENABLED", True)
    monkeypatch.setattr(config, "MT5_DATA_TERMS_CONFIRMED", True)
    monkeypatch.setattr(config, "MT5_SERVER_UTC_OFFSET_HOURS", 2.0)
    monkeypatch.setattr(live_market_data.live_market_service, "_provider_factory", lambda **kwargs: fake)
    yield fake
    live_market_data.live_market_service.reset_for_tests()


def test_mt5_connect_is_blocked_until_both_configuration_gates_are_enabled(client, monkeypatch):
    monkeypatch.setattr(config, "MT5_LIVE_DATA_ENABLED", False)
    monkeypatch.setattr(config, "MT5_DATA_TERMS_CONFIRMED", True)
    response = client.post("/api/live-market/connect")
    assert response.status_code == 409
    assert "disabled" in response.json()["detail"].lower()

    monkeypatch.setattr(config, "MT5_LIVE_DATA_ENABLED", True)
    monkeypatch.setattr(config, "MT5_DATA_TERMS_CONFIRMED", False)
    response = client.post("/api/live-market/connect")
    assert response.status_code == 409
    assert "confirmation" in response.json()["detail"].lower()


def test_fake_mt5_connect_snapshot_status_and_history(client, fake_mt5_bridge):
    connected = client.post("/api/live-market/connect")
    assert connected.status_code == 200, connected.text
    assert connected.json()["connected"] is True
    assert connected.json()["broker_label"] == "Fixture Broker"
    assert connected.json()["live_trading_enabled"] is False

    snapshot = client.post("/api/live-market/snapshot")
    assert snapshot.status_code == 200, snapshot.text
    payload = snapshot.json()
    assert payload["quote_count"] == 7
    assert payload["valid_quote_count"] == 7
    assert payload["server_utc_offset_hours"] == 2.0
    assert payload["mode"] == "READ_ONLY_QUOTE_SNAPSHOT"

    status = client.get("/api/live-market/status").json()
    assert status["connected"] is True
    assert len(status["latest_quotes"]) == 7
    assert {item["symbol"] for item in status["latest_quotes"]} == set(config.MT5_SYMBOL_MAP)
    assert all(item["server_utc_offset_seconds"] == 7200 for item in status["latest_quotes"])

    history = client.get("/api/live-market/snapshots?symbol=EURUSD&limit=10")
    assert history.status_code == 200
    assert len(history.json()["items"]) == 1
    assert history.json()["items"][0]["quote"]["quality_status"] == "VALID"
    assert history.json()["items"][0]["quote"]["source_event_ts_ms"] == 1_735_696_800_000

    disconnected = client.post("/api/live-market/disconnect")
    assert disconnected.status_code == 200
    assert disconnected.json()["connected"] is False
    assert fake_mt5_bridge.closed is True


def test_live_quote_snapshot_rows_are_append_only(client, fake_mt5_bridge):
    assert client.post("/api/live-market/connect").status_code == 200
    assert client.post("/api/live-market/snapshot").status_code == 200
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with db_session() as conn:
            conn.execute("UPDATE live_quote_snapshots SET bid=0 WHERE symbol='EURUSD'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with db_session() as conn:
            conn.execute("DELETE FROM live_quote_snapshots WHERE symbol='EURUSD'")


def test_mt5_provider_reads_only_quotes_and_maps_symbols(monkeypatch):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    class FakeTerminal:
        def __init__(self):
            self.selected = []
            self.shutdown_calls = 0

        def initialize(self):
            return True

        def terminal_info(self):
            return SimpleNamespace(connected=True, name="MT5 Fixture", company="Fixture Broker")

        def version(self):
            return (5, 0, 6231)

        def symbol_select(self, symbol, enabled):
            self.selected.append((symbol, enabled))
            return True

        def symbol_info(self, symbol):
            return SimpleNamespace(point=0.00001, digits=5)

        def symbol_info_tick(self, symbol):
            return SimpleNamespace(
                time=now_ms // 1000,
                time_msc=now_ms,
                bid=1.1,
                ask=1.1002,
                last=0.0,
                volume=0,
                volume_real=0.0,
                flags=2,
            )

        def last_error(self):
            return (0, "OK")

        def shutdown(self):
            self.shutdown_calls += 1

    monkeypatch.setattr("apps.api.app.providers.mt5_live.sys.platform", "win32")
    fake = FakeTerminal()
    provider = MetaTrader5QuoteProvider(
        symbol_map={**config.MT5_SYMBOL_MAP, "EURUSD": "EURUSD.a"},
        mt5_module=fake,
    )
    terminal = provider.connect()
    assert terminal["company"] == "Fixture Broker"
    rows = provider.snapshot()
    assert len(rows) == 7
    assert rows[0]["source_symbol"] == "EURUSD.a"
    assert rows[0]["quality_status"] == "VALID"
    assert rows[0]["server_utc_offset_seconds"] == 0
    assert rows[0]["source_event_ts_ms"] == rows[0]["event_ts_ms"]
    assert len(fake.selected) == 7
    provider.disconnect()
    assert fake.shutdown_calls == 1


def test_mt5_provider_corrects_server_clock_offset_and_preserves_raw_timestamp(monkeypatch):
    utc_now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    raw_server_time_ms = utc_now_ms + 2 * 60 * 60 * 1000

    class OffsetTerminal:
        def initialize(self):
            return True

        def terminal_info(self):
            return SimpleNamespace(connected=True, name="MT5 Fixture", company="MetaQuotes Ltd.")

        def version(self):
            return (5, 0, 6231)

        def symbol_select(self, symbol, enabled):
            return True

        def symbol_info(self, symbol):
            return SimpleNamespace(point=0.00001, digits=5)

        def symbol_info_tick(self, symbol):
            return SimpleNamespace(
                time=raw_server_time_ms // 1000,
                time_msc=raw_server_time_ms,
                bid=1.1,
                ask=1.1002,
                last=0.0,
                volume=0,
                volume_real=0.0,
                flags=2,
            )

        def last_error(self):
            return (0, "OK")

        def shutdown(self):
            pass

    monkeypatch.setattr("apps.api.app.providers.mt5_live.sys.platform", "win32")
    provider = MetaTrader5QuoteProvider(
        symbol_map=config.MT5_SYMBOL_MAP,
        server_utc_offset_hours=2,
        mt5_module=OffsetTerminal(),
    )
    provider.connect()
    quote = provider.snapshot()[0]
    provider.disconnect()

    assert quote["source_event_ts_ms"] == raw_server_time_ms
    assert quote["event_ts_ms"] == raw_server_time_ms - 7_200_000
    assert quote["server_utc_offset_seconds"] == 7_200
    assert quote["quality_status"] == "VALID"
    assert -1 <= quote["age_seconds"] <= 5
    assert datetime.fromisoformat(quote["event_time"]).tzinfo == timezone.utc


def test_mt5_provider_supports_fractional_server_offsets(monkeypatch):
    provider = MetaTrader5QuoteProvider(server_utc_offset_hours=5.5, mt5_module=object())
    assert provider.server_utc_offset_seconds == 19_800


def test_mt5_provider_rejects_invalid_server_offsets():
    with pytest.raises(ValueError, match=r"between -14 and \+14"):
        MetaTrader5QuoteProvider(server_utc_offset_hours=15)
    with pytest.raises(ValueError, match=r"between -14 and \+14"):
        MetaTrader5QuoteProvider(server_utc_offset_hours=float("nan"))


def test_mt5_provider_rejects_non_finite_quote_prices(monkeypatch):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    class NonFiniteTerminal:
        def initialize(self):
            return True

        def terminal_info(self):
            return SimpleNamespace(connected=True, name="MT5 Fixture", company="Fixture Broker")

        def version(self):
            return (5, 0, 6231)

        def symbol_select(self, symbol, enabled):
            return True

        def symbol_info(self, symbol):
            return SimpleNamespace(point=0.00001, digits=5)

        def symbol_info_tick(self, symbol):
            return SimpleNamespace(
                time=now_ms // 1000,
                time_msc=now_ms,
                bid=float("nan"),
                ask=float("inf"),
                last=float("nan"),
                volume=float("inf"),
                volume_real=0.0,
                flags=2,
            )

        def last_error(self):
            return (0, "OK")

        def shutdown(self):
            pass

    monkeypatch.setattr("apps.api.app.providers.mt5_live.sys.platform", "win32")
    provider = MetaTrader5QuoteProvider(mt5_module=NonFiniteTerminal())
    provider.connect()
    rows = provider.snapshot()
    assert len(rows) == 7
    assert rows[0]["quality_status"] == "INVALID_PRICE"
    assert rows[0]["bid"] is None
    assert rows[0]["ask"] is None
    assert rows[0]["spread"] is None
    assert rows[0]["last"] is None
    assert rows[0]["volume"] is None
    provider.disconnect()
