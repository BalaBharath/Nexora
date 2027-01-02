from datetime import date, datetime, timezone
import sqlite3

import pytest


def _tick_bars(symbol: str, count: int = 60) -> list[dict]:
    start = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    rows = []
    price = 1.2
    for index in range(count):
        price -= 0.0001
        bucket = start + index * 60_000
        middle_open = price + 0.00005
        middle_high = price + 0.00012
        middle_low = price - 0.00012
        rows.append({
            "provider_id": "fixture-provider", "symbol": symbol, "timeframe": "1m",
            "bucket_start_ts_ms": bucket, "bucket_end_ts_ms": bucket + 60_000,
            "first_event_ts_ms": bucket + 1_000, "last_event_ts_ms": bucket + 59_000,
            "bid_open": middle_open - 0.00005, "ask_open": middle_open + 0.00005,
            "bid_high": middle_high - 0.00005, "ask_high": middle_high + 0.00005,
            "bid_low": middle_low - 0.00005, "ask_low": middle_low + 0.00005,
            "bid_close": price - 0.00005, "ask_close": price + 0.00005,
            "mid_open": middle_open, "mid_high": middle_high, "mid_low": middle_low,
            "mid_close": price, "spread_mean": 0.0001, "tick_count": 8,
        })
    return rows


def test_replay_uses_one_run_wide_portfolio_and_persists_immutable_execution_journal(client, monkeypatch):
    from apps.api.app.core.database import db_session
    from apps.api.app.services import algorithm_replay

    symbols = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF"]
    monkeypatch.setattr(
        algorithm_replay,
        "read_tick_bars",
        lambda symbol, *args, **kwargs: _tick_bars(symbol),
    )
    monkeypatch.setattr(algorithm_replay, "list_facts_as_of", lambda *args, **kwargs: [])

    result = algorithm_replay.run_algorithm_replay(
        symbols=symbols,
        timeframe="1m",
        start_date=date(2027, 1, 1),
        end_date=date(2027, 1, 1),
        provider_id="fixture-provider",
        strategy_ids=["rsi_reversion"],
        source_delay_seconds=0,
        commission_bps_per_side=2,
        slippage_bps_per_side=0.5,
        quantity_units=1000,
        max_decisions=300,
    )

    summary = result["summary"]
    assert summary["status"] == "COMPLETED"
    assert summary["portfolio_key"] == f"historical-replay:{summary['run_id']}"
    assert summary["portfolio_risk_scope"] == "ONE_RUN_WIDE_BOOK_SHARED_BY_ALL_SELECTED_SYMBOLS_AND_STRATEGIES"
    assert summary["simulated_executions"] == 5
    assert summary["open_positions_at_end"] == 5
    skipped_count = summary["skipped_executions"]
    assert skipped_count >= 1
    assert summary["execution_journal_events"] == 5 + skipped_count
    assert summary["entry_events"] == 5
    assert summary["exit_events"] == 0
    assert summary["skipped_events"] == skipped_count
    assert summary["profitability_claim"] is False
    assert summary["live_trading_enabled"] is False

    # The shared paper ledger must show one run-level book, not isolated
    # symbol/strategy books. The sixth pair keeps proposing while oversold, so
    # each repeated attempt is correctly rejected by the same five-slot limit.
    state = client.get("/api/paper-engine/state").json()
    run_orders = [item for item in state["orders"] if item["portfolio_key"] == summary["portfolio_key"]]
    assert len(run_orders) == 5 + skipped_count
    assert sum(item["status"] == "FILLED" for item in run_orders) == 5
    rejected_orders = [item for item in run_orders if item["status"] == "REJECTED"]
    assert len(rejected_orders) == skipped_count
    assert {item["symbol"] for item in rejected_orders} == {symbols[-1]}
    assert all("portfolio position limit reached" in item["rejection_reason"].lower()
               for item in rejected_orders)
    assert all(item["mode"] == "HISTORICAL_PAPER" for item in run_orders)

    # A previously saved run exposes the persisted journal through the detail API.
    response = client.get(f"/api/algorithm-engine/replays/{summary['run_id']}")
    assert response.status_code == 200, response.text
    detail = response.json()
    journal = detail["execution_journal"]
    assert len(journal) == summary["execution_journal_events"]
    assert sum(item["action"] == "ENTRY" for item in journal) == 5
    assert sum(item["action"] == "SKIPPED" for item in journal) == skipped_count
    assert all(item["decision_id"] and item["snapshot_sha256"] for item in journal)
    assert all(item["journal_id"] for item in journal)
    assert len(detail["executions"]) == 5
    assert len(detail["skipped_executions"]) == skipped_count
    assert detail["simulated_only"] is True
    assert detail["live_trading_enabled"] is False

    # Journal rows are immutable: neither UPDATE nor DELETE is permitted.
    journal_id = journal[0]["journal_id"]
    with pytest.raises(sqlite3.IntegrityError):
        with db_session() as conn:
            conn.execute(
                "UPDATE algorithm_replay_execution_journal SET event_type='CORRUPTED' WHERE journal_id=?",
                (journal_id,),
            )
    with pytest.raises(sqlite3.IntegrityError):
        with db_session() as conn:
            conn.execute(
                "DELETE FROM algorithm_replay_execution_journal WHERE journal_id=?",
                (journal_id,),
            )

    assert client.get("/").json()["live_trading_enabled"] is False
