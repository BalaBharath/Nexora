from datetime import date, datetime, timezone

def _tick_bars():
    start = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    rows = []
    price = 1.2
    for index in range(60):
        price -= 0.0001
        bucket = start + index * 60_000
        middle_open = price + 0.00005
        middle_high = price + 0.00012
        middle_low = price - 0.00012
        rows.append({
            "provider_id": "fixture-provider", "symbol": "EURUSD", "timeframe": "1m",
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

def test_point_in_time_replay_uses_only_fixture_quotes_and_shared_paper_ledger(client, monkeypatch):
    from apps.api.app.services import algorithm_replay

    rows = _tick_bars()
    monkeypatch.setattr(algorithm_replay, "read_tick_bars",
                        lambda *args, **kwargs: rows)
    monkeypatch.setattr(algorithm_replay, "list_facts_as_of",
                        lambda *args, **kwargs: [])

    result = algorithm_replay.run_algorithm_replay(
        symbols=["EURUSD"], timeframe="1m", start_date=date(2027, 1, 1),
        end_date=date(2027, 1, 1), provider_id="fixture-provider",
        strategy_ids=["rsi_reversion"], source_delay_seconds=0,
        commission_bps_per_side=2, slippage_bps_per_side=0.5,
        quantity_units=1000, max_decisions=100,
    )
    assert result["summary"]["status"] == "COMPLETED"
    assert result["summary"]["decisions"] == 44
    assert result["summary"]["simulated_executions"] == 1
    assert result["summary"]["open_positions_at_end"] == 1
    assert result["decisions"][0]["decision"] == "LONG"
    assert result["executions"][0]["action"] == "ENTRY"
    assert result["summary"]["profitability_claim"] is False
    state = client.get("/api/paper-engine/state").json()
    assert any(item["mode"] == "HISTORICAL_PAPER" for item in state["orders"])
    assert state["live_trading_enabled"] is False
