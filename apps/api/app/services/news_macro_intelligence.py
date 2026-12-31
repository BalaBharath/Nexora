from __future__ import annotations

import re
from typing import Any

FOREX_PAIRS = {
    "EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD"),
    "USDJPY": ("USD", "JPY"), "AUDUSD": ("AUD", "USD"),
    "USDCAD": ("USD", "CAD"), "USDCHF": ("USD", "CHF"),
    "NZDUSD": ("NZD", "USD"),
}

CURRENCY_TERMS = {
    "USD": (r"\bfederal reserve\b", r"\bfed\b", r"\bfomc\b", r"\bpowell\b",
            r"\bunited states\b", r"\bu\.s\.\b", r"\bus dollar\b", r"\btreasury\b",
            r"\bnonfarm\b", r"\bpce\b", r"\bwall street\b"),
    "EUR": (r"\becb\b", r"\beuropean central bank\b", r"\beurozone\b", r"\beuro area\b",
            r"\beuro\b", r"\blagarde\b", r"\bdeutsche bundesbank\b"),
    "GBP": (r"\bbank of england\b", r"\bboe\b", r"\bsterling\b", r"\bpound sterling\b",
            r"\bunited kingdom\b", r"\buk economy\b", r"\bbailey\b"),
    "JPY": (r"\bbank of japan\b", r"\bboj\b", r"\byen\b", r"\bjapan\b", r"\bueda\b"),
    "AUD": (r"\breserve bank of australia\b", r"\brba\b", r"\baustralia\b", r"\baustralian dollar\b"),
    "CAD": (r"\bbank of canada\b", r"\bboc\b", r"\bcanada\b", r"\bcanadian dollar\b", r"\bloonie\b"),
    "CHF": (r"\bswiss national bank\b", r"\bsnb\b", r"\bswitzerland\b", r"\bswiss franc\b"),
    "NZD": (r"\breserve bank of new zealand\b", r"\brbnz\b", r"\bnew zealand\b", r"\bkiwi\b"),
}

CRITICAL_TERMS = (
    "interest rate", "rate decision", "policy rate", "monetary policy", "rate cut",
    "rate hike", "consumer price index", "inflation", "cpi", "pce price", "payroll",
    "employment report", "unemployment rate", "gross domestic product", r"\bgdp\b",
    "fomc", "central bank decision", "rate statement",
)
HIGH_TERMS = (
    "central bank", "bond yield", "treasury yield", "government bond", "pmi",
    "retail sales", "trade tariff", "tariffs", "sanctions", "fiscal policy", "budget deficit",
    "oil prices", "energy prices", "trade balance", "current account", "minutes",
)


def _has(text: str, term: str) -> bool:
    if term.startswith("\\b"):
        return re.search(term, text, flags=re.IGNORECASE) is not None
    return term in text


def analyze_market_relevance(title: str, description: str = "", scope: str | None = None) -> dict[str, Any]:
    """Deterministic routing/triage only; it deliberately does not infer trade direction."""
    text = f"{title or ''} {description or ''}".lower()
    currencies = [currency for currency, terms in CURRENCY_TERMS.items()
                  if any(_has(text, term) for term in terms)]
    if not currencies and scope:
        tokens = {x.strip().upper() for x in re.split(r"[,;| ]+", scope) if x.strip()}
        currencies = [x for x in CURRENCY_TERMS if x in tokens]

    matched_critical = [term.strip("\\b") for term in CRITICAL_TERMS if _has(text, term)]
    matched_high = [term.strip("\\b") for term in HIGH_TERMS if _has(text, term)]
    impact_tier = "CRITICAL" if matched_critical else "HIGH" if matched_high else "WATCH"
    pairs = [pair for pair, (base, quote) in FOREX_PAIRS.items()
             if base in currencies or quote in currencies]
    return {
        "currencies": currencies,
        "relevant_pairs": pairs,
        "relevance_band": "MULTI_CURRENCY" if len(currencies) > 1 else "SINGLE_CURRENCY" if currencies else "UNMAPPED",
        "impact_tier": impact_tier,
        "themes": sorted(set(matched_critical + matched_high)),
        "direction_bias": "NOT_ASSESSED",
        "confidence": "NOT_CALIBRATED",
        "method": "deterministic_keyword_routing.v1",
    }


def assess_fact_provenance(fact: dict[str, Any]) -> dict[str, str]:
    """Classify source lineage and timestamp assurance without a fabricated trust score."""
    provider = str(fact.get("source_name") or "unknown").strip().lower()
    if provider in {"fred_alfred", "fred"}:
        source_class = "OFFICIAL_STATISTICAL_PROVIDER"
        source_note = "Official US statistical series; values may be revised across ALFRED vintages."
    elif provider in {"gdelt_doc", "gdelt_gkg"}:
        source_class = "AGGREGATED_NEWS_METADATA"
        source_note = "Aggregator-indexed metadata; publisher content and context are not independently verified here."
    elif provider == "timestamped_calendar_csv" or fact.get("fact_type") == "ECONOMIC_RELEASE":
        source_class = "IMPORTED_CALENDAR_EXPORT"
        source_note = "User-imported provider export; source identity is retained but the file is not independently verified."
    else:
        source_class = "UNCLASSIFIED_PROVIDER"
        source_note = "Provider class is not recognized by the current source registry."

    if fact.get("public_available_at"):
        timestamp_assurance = "PUBLIC_TIMESTAMP_DECLARED"
    elif fact.get("source_available_at"):
        timestamp_assurance = "SOURCE_TIMESTAMP_RECONSTRUCTION"
    elif fact.get("observed_at"):
        timestamp_assurance = "NEXORA_OBSERVED_TIME_ONLY"
    else:
        timestamp_assurance = "AVAILABILITY_UNKNOWN"
    return {
        "source_class": source_class,
        "timestamp_assurance": timestamp_assurance,
        "assessment": "PROVENANCE_CLASSIFICATION_ONLY_NOT_A_FACT_CHECK_OR_NUMERIC_RELIABILITY_SCORE",
        "note": source_note,
    }


def summarize_news_macro_facts(facts: list[dict[str, Any]], symbols: list[str]) -> dict[str, Any]:
    """Build a compact symbol-scoped context for the replay agent trace."""
    by_symbol: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        relevant: list[dict[str, Any]] = []
        for fact in facts:
            payload = fact.get("payload") or {}
            title = payload.get("headline") or payload.get("event_name") or payload.get("series_title") or ""
            relevance = payload.get("market_intelligence") or analyze_market_relevance(title, scope=fact.get("scope"))
            if symbol in relevance.get("relevant_pairs", []):
                relevant.append({
                    "fact_id": fact.get("fact_id"), "fact_type": fact.get("fact_type"),
                    "title": title, "available_at": fact.get("available_at"),
                    "impact_tier": relevance.get("impact_tier", "WATCH"),
                    "currencies": relevance.get("currencies", []),
                    "source_name": fact.get("source_name", "unknown"),
                    "source_provenance": assess_fact_provenance(fact),
                    "direction_bias": "NOT_ASSESSED",
                })
        relevant.sort(key=lambda x: (x.get("available_at") or "", x.get("fact_id") or ""), reverse=True)
        by_symbol[symbol] = {
            "relevant_fact_count": len(relevant),
            "critical_fact_count": sum(x["impact_tier"] == "CRITICAL" for x in relevant),
            "high_fact_count": sum(x["impact_tier"] == "HIGH" for x in relevant),
            "highlights": relevant[:10],
            "source_classes": sorted({x["source_provenance"]["source_class"] for x in relevant}),
            "trade_direction": "NOT_ASSESSED",
        }
    return {
        "agent": "news_macro_intelligence",
        "version": "0.9.0",
        "status": "CONTEXT_ONLY",
        "fact_count": len(facts),
        "by_symbol": by_symbol,
        "limitations": [
            "Keyword routing is deterministic triage, not semantic news understanding.",
            "No bullish/bearish direction or price impact is inferred.",
            "Source classes and timestamp assurance are provenance labels, not a numeric reliability score or independent fact check.",
            "Current EMA/RSI strategy rules are not changed by this context.",
        ],
    }
