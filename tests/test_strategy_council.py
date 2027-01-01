from apps.api.app.services.strategy_council import evaluate_candidate


def _candidate():
    return {"candidate_id": "EURUSD:1m:trend:2027-01-01T00:01:00Z", "symbol": "EURUSD",
            "direction": "LONG", "strategy_id": "trend_continuation", "signal_strength": 0.82}


def _item():
    return {"symbol": "EURUSD", "active_source_connected": True, "data_state": "READY",
            "features": {"ema20": 1.105, "ema50": 1.102, "return_5_bps": 3.2},
            "regime": {"regime": "TRENDING_UP", "explanation": "EMA and momentum align."},
            "last_quote": {"bid": 1.1049, "ask": 1.1050}}


def test_council_qualifies_only_for_separate_risk_review():
    result = evaluate_candidate(_candidate(), _item(), 5.0)
    assert result["decision"] == "QUALIFIED_FOR_RISK_REVIEW"
    assert result["qualified_for_risk_review"] is True
    assert result["supportive_votes"] == 3
    assert result["execution"] == "NOT_SUBMITTED_BY_COUNCIL"
    assert result["live_trading_enabled"] is False


def test_stale_data_is_hard_blocked():
    item = _item()
    item["data_state"] = "STALE_BARS"
    result = evaluate_candidate(_candidate(), item, 5.0)
    assert result["decision"] == "NO_TRADE"
    assert "LIVE_DATA_NOT_READY" in result["hard_blockers"]


def test_wide_spread_is_hard_blocked():
    item = _item()
    item["last_quote"] = {"bid": 1.1000, "ask": 1.1010}
    result = evaluate_candidate(_candidate(), item, 5.0)
    assert "SPREAD_OR_QUOTE_GATE_FAILED" in result["hard_blockers"]


def test_news_agent_abstains_instead_of_fabricating_event_approval():
    result = evaluate_candidate(_candidate(), _item(), 5.0)
    news = next(agent for agent in result["agents"] if agent["agent_id"] == "news_event")
    assert news["status"] == "ABSTAINED"
    assert "not connected" in news["reason"]


def test_regime_disagreement_blocks_candidate():
    item = _item()
    item["regime"] = {"regime": "HIGH_VOLATILITY", "explanation": "Volatility elevated."}
    result = evaluate_candidate(_candidate(), item, 5.0)
    assert result["decision"] == "NO_TRADE"
    assert "REGIME_NOT_ALIGNED" in result["hard_blockers"]
