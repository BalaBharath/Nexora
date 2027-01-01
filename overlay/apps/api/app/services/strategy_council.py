"""Deterministic specialist-agent council for explainable research decisions.

These are transparent rule modules, not autonomous AI models or probabilities.
They only qualify a candidate for the separate portfolio-risk review.
"""
from __future__ import annotations

from typing import Any

from .live_intelligence import live_intelligence_service


def _finite(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def evaluate_candidate(candidate: dict[str, Any], item: dict[str, Any],
                       maximum_spread_bps: float = 5.0) -> dict[str, Any]:
    direction = str(candidate.get("direction") or "").upper()
    strategy_id = str(candidate.get("strategy_id") or "")
    features = item.get("features") or {}
    regime = item.get("regime") or {}
    quote = item.get("last_quote") or {}
    data_state = str(item.get("data_state") or "UNKNOWN")
    data_ok = bool(item.get("active_source_connected")) and data_state == "READY"

    ema20, ema50 = _finite(features.get("ema20")), _finite(features.get("ema50"))
    trend_ok = None if ema20 is None or ema50 is None else (
        ema20 > ema50 if direction == "LONG" else ema20 < ema50 if direction == "SHORT" else False
    )
    momentum = _finite(features.get("return_5_bps"))
    momentum_ok = None if momentum is None else (
        momentum > 0 if direction == "LONG" else momentum < 0 if direction == "SHORT" else False
    )
    regime_name = str(regime.get("regime") or "UNKNOWN")
    if strategy_id == "trend_continuation":
        regime_ok = regime_name == ("TRENDING_UP" if direction == "LONG" else "TRENDING_DOWN")
    elif strategy_id == "range_mean_reversion":
        regime_ok = regime_name == "RANGING"
    else:
        regime_ok = regime_name not in {"INSUFFICIENT_DATA", "HIGH_VOLATILITY"}

    bid, ask = _finite(quote.get("bid")), _finite(quote.get("ask"))
    if bid is None or ask is None or bid <= 0 or ask < bid:
        spread_bps = None
        spread_ok = False
    else:
        mid = (bid + ask) / 2.0
        spread_bps = (ask - bid) / mid * 10000.0 if mid > 0 else None
        spread_ok = spread_bps is not None and spread_bps <= float(maximum_spread_bps)

    agents = [
        {"agent_id": "data_quality", "label": "Data quality", "status": "PASS" if data_ok else "BLOCKED",
         "reason": f"data_state={data_state}; active broker source={'connected' if item.get('active_source_connected') else 'not confirmed'}"},
        {"agent_id": "market_regime", "label": "Market regime", "status": "PASS" if regime_ok else "DISAGREE",
         "reason": f"{strategy_id or 'candidate'} compared with {regime_name}; {regime.get('explanation') or 'No regime explanation returned.'}"},
        {"agent_id": "trend_alignment", "label": "Trend alignment", "status": "ABSTAINED" if trend_ok is None else "PASS" if trend_ok else "DISAGREE",
         "reason": "EMA20/EMA50 are unavailable." if trend_ok is None else f"EMA20 {ema20:.8g}, EMA50 {ema50:.8g}, direction {direction}."},
        {"agent_id": "momentum", "label": "Momentum", "status": "ABSTAINED" if momentum_ok is None else "PASS" if momentum_ok else "DISAGREE",
         "reason": "Five-bar return is unavailable." if momentum_ok is None else f"Five-bar return {momentum:.3f} bps versus {direction} direction."},
        {"agent_id": "spread_cost", "label": "Spread and cost", "status": "PASS" if spread_ok else "BLOCKED",
         "reason": "A valid current two-sided quote is required." if spread_bps is None else f"Current broker spread {spread_bps:.3f} bps; configured ceiling {maximum_spread_bps:.3f} bps."},
        {"agent_id": "news_event", "label": "News and event context", "status": "ABSTAINED",
         "reason": "A live point-in-time news/event adapter is not connected to this candidate snapshot; no news approval is assumed."},
    ]
    supportive_votes = sum(agent["status"] == "PASS" for agent in agents[1:4])
    hard_blockers = []
    if not data_ok:
        hard_blockers.append("LIVE_DATA_NOT_READY")
    if not spread_ok:
        hard_blockers.append("SPREAD_OR_QUOTE_GATE_FAILED")
    if not regime_ok:
        hard_blockers.append("REGIME_NOT_ALIGNED")
    qualified = not hard_blockers and supportive_votes >= 2
    return {
        "candidate": candidate,
        "symbol": candidate.get("symbol"),
        "decision": "QUALIFIED_FOR_RISK_REVIEW" if qualified else "NO_TRADE",
        "qualified_for_risk_review": qualified,
        "supportive_votes": supportive_votes,
        "hard_blockers": hard_blockers,
        "spread_bps": round(spread_bps, 6) if spread_bps is not None else None,
        "agents": agents,
        "decision_reason": (
            "Specialist rules agree sufficiently; independent portfolio risk approval is still required."
            if qualified else "The candidate did not pass the specialist council: " + ", ".join(hard_blockers or ["insufficient supporting votes"])
        ),
        "execution": "NOT_SUBMITTED_BY_COUNCIL",
        "live_trading_enabled": False,
    }


def build_council_snapshot(timeframe: str = "1m", maximum_spread_bps: float = 5.0) -> dict[str, Any]:
    snapshot = live_intelligence_service.snapshot(timeframe)
    evaluations = []
    ranked = []
    for item in snapshot.get("items", []):
        for candidate in item.get("candidates") or []:
            evaluation = evaluate_candidate(candidate, item, maximum_spread_bps)
            evaluations.append(evaluation)
            if evaluation["qualified_for_risk_review"]:
                ranked.append(evaluation)
    ranked.sort(key=lambda row: float((row.get("candidate") or {}).get("signal_strength") or 0), reverse=True)
    for rank, row in enumerate(ranked, start=1):
        row["council_rank"] = rank
    return {
        "timeframe": timeframe,
        "computed_at": snapshot.get("computed_at"),
        "source_provider_id": snapshot.get("source_provider_id"),
        "source_broker_label": snapshot.get("source_broker_label"),
        "active_adapter_connected": snapshot.get("active_adapter_connected", False),
        "candidate_count": len(evaluations),
        "qualified_count": len(ranked),
        "ranking_basis": "existing deterministic rule strength; not win probability or expected return",
        "items": snapshot.get("items", []),
        "evaluations": evaluations,
        "ranked_candidates": ranked,
        "live_trading_enabled": False,
    }
