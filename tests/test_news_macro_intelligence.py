from apps.api.app.services.news_macro_intelligence import analyze_market_relevance, summarize_news_macro_facts
from apps.api.app.services.news_macro_connectors import (
    _conservative_vintage_timestamp, _gdelt_stamp, _parse_gkg_v21_row,
)


def test_us_macro_terms_route_to_usd_pairs_without_direction_claim():
    result = analyze_market_relevance("Federal Reserve signals interest rate decision after US CPI report")
    assert "USD" in result["currencies"]
    assert "EURUSD" in result["relevant_pairs"]
    assert "USDJPY" in result["relevant_pairs"]
    assert result["impact_tier"] == "CRITICAL"
    assert result["direction_bias"] == "NOT_ASSESSED"


def test_multiple_currency_story_routes_to_cross_relevant_pairs():
    result = analyze_market_relevance("ECB and Bank of Japan discuss monetary policy")
    assert "EUR" in result["currencies"]
    assert "JPY" in result["currencies"]
    assert "EURUSD" in result["relevant_pairs"]
    assert "USDJPY" in result["relevant_pairs"]


def test_unmapped_article_is_not_assigned_all_currency_pairs():
    result = analyze_market_relevance("A local sports club opens a new stadium")
    assert result["currencies"] == []
    assert result["relevant_pairs"] == []
    assert result["relevance_band"] == "UNMAPPED"


def test_scope_fallback_routes_official_macro_series():
    result = analyze_market_relevance("Consumer Price Index", scope="USD")
    assert result["currencies"] == ["USD"]
    assert "GBPUSD" in result["relevant_pairs"]


def test_macro_fact_summary_is_pair_scoped_and_context_only():
    facts = [{
        "fact_id": "f1", "fact_type": "MACRO", "scope": "USD", "available_at": "2025-01-01T23:59:59+00:00",
        "payload": {"series_title": "US CPI", "market_intelligence": {
            "currencies": ["USD"], "relevant_pairs": ["EURUSD", "GBPUSD"], "impact_tier": "CRITICAL"}},
    }]
    summary = summarize_news_macro_facts(facts, ["EURUSD", "USDJPY"])
    assert summary["status"] == "CONTEXT_ONLY"
    assert summary["by_symbol"]["EURUSD"]["relevant_fact_count"] == 1
    assert summary["by_symbol"]["USDJPY"]["relevant_fact_count"] == 0
    assert summary["by_symbol"]["EURUSD"]["trade_direction"] == "NOT_ASSESSED"


def test_alfred_vintage_date_is_conservatively_mapped_to_utc_day_end():
    assert _conservative_vintage_timestamp("2025-03-12") == "2025-03-12T23:59:59+00:00"


def test_gdelt_first_seen_timestamp_is_parsed_as_utc():
    assert _gdelt_stamp("20250312153045") == "2025-03-12T15:30:45+00:00"


def test_impact_tier_is_a_triage_label_not_a_buy_sell_signal():
    result = analyze_market_relevance("Bank of England rate cut speculation")
    assert result["impact_tier"] in {"CRITICAL", "HIGH", "WATCH"}
    assert result["direction_bias"] == "NOT_ASSESSED"
    assert result["confidence"] == "NOT_CALIBRATED"


def test_gkg_v21_row_keeps_publication_and_source_batch_times_separate():
    fields = [""] * 27
    fields[0] = "20250101121500-T10"
    fields[1] = "20250101114530"
    fields[2] = "1"
    fields[3] = "Reuters"
    fields[4] = "https://www.example.com/fed-policy"
    fields[7] = "ECON_CURRENCY;ECON_INTEREST_RATE"
    fields[9] = "1#United States#US#US##38.0#-97.0#US"
    fields[11] = "Jerome Powell"
    fields[13] = "Federal Reserve; US Treasury"
    fields[15] = "-1.2,2.0,3.2,5.2,10.0,2.0,1000"
    fields[23] = "Federal Open Market Committee,120; US Dollar,240"
    item = _parse_gkg_v21_row(fields)
    assert item is not None
    assert item["published_at"] == "2025-01-01T11:45:30+00:00"
    assert item["gkg_batch_at"] == "2025-01-01T12:15:00+00:00"
    assert item["public_available_at"] == item["published_at"]
    assert item["event_time"] == item["published_at"]
    assert item["scope"] == "USD"
    assert item["market_intelligence"]["direction_bias"] == "NOT_ASSESSED"


def test_gkg_rows_with_unknown_publication_time_do_not_invent_it():
    fields = [""] * 27
    fields[0] = "20250101121500-10"
    fields[1] = "0"
    fields[2] = "1"
    fields[3] = "Reuters"
    fields[4] = "https://www.example.com/fed-policy"
    fields[7] = "ECON_CURRENCY"
    fields[11] = "Jerome Powell"
    fields[13] = "Federal Reserve"
    item = _parse_gkg_v21_row(fields)
    assert item is not None
    assert item["published_at"] is None
    assert item["public_available_at"] is None
    assert item["event_time"] == item["gkg_batch_at"]


def test_gkg_parser_rejects_non_web_or_malformed_rows():
    assert _parse_gkg_v21_row([""] * 26) is None
    fields = [""] * 27
    fields[0] = "20250101121500-1"
    fields[1] = "20250101114530"
    fields[2] = "2"  # Citation-only collection is not a public URL.
    fields[4] = "offline citation"
    assert _parse_gkg_v21_row(fields) is None


def test_live_scan_runs_news_macro_agent_without_breaking_the_shared_pipeline(client):
    """Regression: a live scan initializes news context before agent inputs."""
    fact = client.post("/api/point-in-time/facts", json={
        "fact_key": "live-news-context-test", "fact_type": "NEWS", "scope": "USD",
        "event_time": "2025-01-01T12:00:00Z", "published_at": None,
        "public_available_at": None, "source_available_at": None,
        "source_id": "test-feed", "source_name": "test-feed", "revision": 1,
        "payload": {"headline": "Federal Reserve discusses US interest rate policy"},
    })
    assert fact.status_code == 200, fact.text

    response = client.post("/api/scan?timeframe=1h&estimated_cost_bps=4")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["orders_placed"] == 0
    assert result["news_macro_intelligence"]["fact_count"] == 1
    assert "EURUSD" in result["news_macro_intelligence"]["by_symbol"]

    runs = client.get("/api/agent-runs").json()["items"]
    news_runs = [item for item in runs if item["agent_id"] == "news_macro_intelligence"]
    assert len(news_runs) == 1
    assert news_runs[0]["output"]["fact_count"] == 1


def test_historical_news_macro_agent_uses_only_facts_available_in_each_snapshot(client):
    """Regression: a future publication enters replay only at its availability instant."""
    from datetime import datetime, timedelta, timezone
    import json
    from apps.api.app.core.database import db_session

    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows = ["timestamp,bar_close_time,open,high,low,close,source_available_at"]
    for index in range(55):
        opened = start + timedelta(hours=index)
        closed = opened + timedelta(hours=1)
        price = 1.1000 + index * 0.0001
        rows.append(
            f"{opened.isoformat()},{closed.isoformat()},{price:.5f},"
            f"{price + 0.0005:.5f},{price - 0.0005:.5f},{price + 0.0001:.5f},{closed.isoformat()}"
        )
    imported = client.post(
        "/api/point-in-time/bars/import-csv?symbol=EURUSD&timeframe=1h&source_id=fixture&source_name=fixture",
        files={"file": ("history.csv", "\n".join(rows), "text/csv")},
    )
    assert imported.status_code == 200, imported.text

    available_at = "2025-01-01T01:30:00Z"
    fact = client.post("/api/point-in-time/facts", json={
        "fact_key": "replay-news-context-test", "fact_type": "NEWS", "scope": "USD",
        "event_time": available_at, "published_at": available_at,
        "public_available_at": available_at, "source_available_at": available_at,
        "source_id": "historical-news-test", "source_name": "historical-news-test", "revision": 1,
        "payload": {"headline": "Federal Reserve policy announcement"},
    })
    assert fact.status_code == 200, fact.text

    replay = client.post("/api/replay/run", json={
        "symbols": ["EURUSD"], "timeframe": "1h",
        "start_at": "2025-01-01T01:00:00Z", "end_at": "2025-01-01T02:00:00Z",
        "availability_policy": "PUBLIC_INFORMATION_REPLAY", "source_name": "fixture", "max_steps": 10,
    })
    assert replay.status_code == 200, replay.text
    session_id = replay.json()["session_id"]

    with db_session() as conn:
        steps = conn.execute(
            "SELECT simulated_at,trace_id FROM replay_steps WHERE session_id=? ORDER BY simulated_at",
            (session_id,),
        ).fetchall()
        agent_rows = conn.execute(
            "SELECT started_at,input_json,output_json FROM agent_runs "
            "WHERE agent_id='news_macro_intelligence' ORDER BY started_at",
        ).fetchall()
    assert [row["simulated_at"] for row in steps] == [
        "2025-01-01T01:00:00+00:00", "2025-01-01T01:30:00+00:00", "2025-01-01T02:00:00+00:00"
    ]
    by_time = {row["started_at"]: (json.loads(row["input_json"]), json.loads(row["output_json"]))
               for row in agent_rows}
    early_input, early_output = by_time["2025-01-01T01:00:00+00:00"]
    available_input, available_output = by_time["2025-01-01T01:30:00+00:00"]
    assert early_input["facts"] == []
    assert early_output["fact_count"] == 0
    assert len(available_input["facts"]) == 1
    assert available_output["fact_count"] == 1
