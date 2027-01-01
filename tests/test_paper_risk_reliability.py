from datetime import datetime, timezone

from apps.api.app.services import paper_risk_reliability as reliability


def test_disconnected_source_reports_all_configured_pairs(monkeypatch):
    monkeypatch.setattr(reliability, "_current_source", lambda: None)
    result = reliability.inspect_quote_reliability(now=datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert result["overall_status"] == "DISCONNECTED"
    assert result["summary"]["disconnected"] == len(reliability.config.MT5_SYMBOL_MAP)
    assert result["live_trading_enabled"] is False


def test_source_error_does_not_claim_healthy(monkeypatch):
    def fail():
        raise RuntimeError("test terminal error")
    monkeypatch.setattr(reliability, "_current_source", fail)
    result = reliability.inspect_quote_reliability()
    assert result["overall_status"] == "DISCONNECTED"
    assert "test terminal error" in result["items"][0]["reason"]


def test_invalid_max_age_rejected():
    import pytest
    with pytest.raises(ValueError):
        reliability.inspect_quote_reliability(max_age_seconds=0)


def test_inspection_classifies_fresh_and_missing_quotes(monkeypatch):
    from contextlib import contextmanager

    class Row(dict):
        pass

    class Result:
        def __init__(self, row): self.row = row
        def fetchone(self): return self.row

    class FakeConn:
        def execute(self, sql, params=()):
            if "sqlite_master" in sql:
                return Result(Row(name="live_ticks"))
            symbol = params[0]
            if symbol == "EURUSD":
                now_ms = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
                return Result(Row(tick_id="t1", event_ts_ms=now_ms-1000, bid=1.1, ask=1.1001,
                                  quality_status="VALID", observed_at="2027-01-01T00:00:00+00:00"))
            return Result(None)

    @contextmanager
    def fake_session():
        yield FakeConn()

    monkeypatch.setattr(reliability, "_current_source", lambda: ("mt5_broker_terminal", "Demo"))
    monkeypatch.setattr(reliability, "db_session", fake_session)
    result = reliability.inspect_quote_reliability(now=datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert result["summary"]["fresh"] == 1
    assert result["summary"]["missing"] == 6
    assert result["overall_status"] == "DEGRADED"


def test_inspection_classifies_stale_quote(monkeypatch):
    from contextlib import contextmanager

    class Row(dict): pass
    class Result:
        def __init__(self, row): self.row = row
        def fetchone(self): return self.row
    class FakeConn:
        def execute(self, sql, params=()):
            if "sqlite_master" in sql: return Result(Row(name="live_ticks"))
            if params[0] == "EURUSD":
                now_ms = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
                return Result(Row(tick_id="old", event_ts_ms=now_ms-120000, bid=1.1, ask=1.1001,
                                  quality_status="VALID", observed_at="2026-12-31T23:58:00+00:00"))
            return Result(None)
    @contextmanager
    def fake_session(): yield FakeConn()
    monkeypatch.setattr(reliability, "_current_source", lambda: ("mt5", "Demo"))
    monkeypatch.setattr(reliability, "db_session", fake_session)
    result = reliability.inspect_quote_reliability(now=datetime(2027, 1, 1, tzinfo=timezone.utc))
    eurusd = next(item for item in result["items"] if item["symbol"] == "EURUSD")
    assert eurusd["status"] == "STALE"


def test_non_finite_max_age_rejected():
    import pytest
    with pytest.raises(ValueError, match="finite positive"):
        reliability.inspect_quote_reliability(max_age_seconds=float("nan"))



def test_non_finite_recorded_bid_is_classified_invalid(monkeypatch):
    from contextlib import contextmanager

    class Result:
        def fetchone(self):
            return {"tick_id": "bad", "event_ts_ms": int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp() * 1000),
                    "bid": float("nan"), "ask": 1.1, "quality_status": "VALID",
                    "observed_at": "2027-01-01T00:00:00+00:00"}

    class FakeConn:
        def execute(self, sql, params=()):
            if "sqlite_master" in sql:
                return type("TableResult", (), {"fetchone": lambda self: {"name": "live_ticks"}})()
            if params[0] == "EURUSD":
                return Result()
            return type("EmptyResult", (), {"fetchone": lambda self: None})()

    @contextmanager
    def fake_session():
        yield FakeConn()

    monkeypatch.setattr(reliability, "_current_source", lambda: ("mt5", "Demo"))
    monkeypatch.setattr(reliability, "db_session", fake_session)
    result = reliability.inspect_quote_reliability(now=datetime(2027, 1, 1, tzinfo=timezone.utc))
    eurusd = next(item for item in result["items"] if item["symbol"] == "EURUSD")
    assert eurusd["status"] == "INVALID"
