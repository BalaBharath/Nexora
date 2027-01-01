"""Nexora source readiness, market-data contract and five-year test protocol.

This module is deliberately side-effect free. Provider checks inspect local
configuration only; they never connect, download, or write to the archive.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Mapping, Sequence

POLICY_VERSION = "nexora.five-year-validation.v1"
REQUIRED_SYMBOLS = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD")
REQUIRED_TIMEFRAMES = ("1m", "5m", "15m", "30m", "1h", "4h", "1d")
HIGHER_TIMEFRAMES = frozenset({"1h", "4h", "1d"})


def _coerce_date(value: date | str, field: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO date in YYYY-MM-DD format") from exc


def _add_years(value: date, years: int) -> date:
    """Calendar-year addition with 29 February clamped to 28 February."""
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)


def build_five_year_validation_plan(
    start_date: date | str,
    end_date: date | str,
    development_years: int = 2,
    minimum_history_years: int = 5,
) -> dict[str, Any]:
    """Create an inclusive-date, non-overlapping development/OOS plan.

    Years 1-2 are the development window. The out-of-sample window begins on
    the exact anniversary at the start of year 3 and remains locked through
    the selected end date. Creating this plan does not verify archive coverage
    or strategy performance.
    """
    start = _coerce_date(start_date, "start_date")
    end = _coerce_date(end_date, "end_date")
    if start > end:
        raise ValueError("start_date must be on or before end_date")
    if development_years != 2:
        raise ValueError("This Nexora policy fixes development_years at 2")
    if minimum_history_years != 5:
        raise ValueError("This Nexora policy requires at least five calendar years")

    end_exclusive = end + timedelta(days=1)
    minimum_end_exclusive = _add_years(start, minimum_history_years)
    if end_exclusive < minimum_end_exclusive:
        minimum_end = minimum_end_exclusive - timedelta(days=1)
        raise ValueError(
            "The selected history is shorter than five calendar years; "
            f"choose an end date on or after {minimum_end.isoformat()}."
        )

    test_start = _add_years(start, development_years)
    if test_start >= end_exclusive:
        raise ValueError("The selected range leaves no out-of-sample test period")
    development_end = test_start - timedelta(days=1)
    plan_material = {
        "policy_version": POLICY_VERSION,
        "start_date": start.isoformat(),
        "development_end_date": development_end.isoformat(),
        "out_of_sample_start_date": test_start.isoformat(),
        "end_date": end.isoformat(),
    }
    plan_id = hashlib.sha256(
        json.dumps(plan_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]

    return {
        "plan_id": plan_id,
        "policy_version": POLICY_VERSION,
        "status": "PLAN_ONLY_NOT_DATA_VALIDATED",
        "history": {
            "start_date_inclusive": start.isoformat(),
            "end_date_inclusive": end.isoformat(),
            "end_date_exclusive": end_exclusive.isoformat(),
            "minimum_calendar_years_required": minimum_history_years,
        },
        "development_period": {
            "label": "YEARS_1_TO_2_DEVELOPMENT",
            "start_date_inclusive": start.isoformat(),
            "end_date_inclusive": development_end.isoformat(),
            "end_date_exclusive": test_start.isoformat(),
            "purpose": [
                "strategy implementation and debugging",
                "feature and parameter development",
                "inner chronological validation and cost sensitivity",
            ],
        },
        "out_of_sample_period": {
            "label": "YEAR_3_THROUGH_END_LOCKED_TEST",
            "start_date_inclusive": test_start.isoformat(),
            "end_date_inclusive": end.isoformat(),
            "end_date_exclusive": end_exclusive.isoformat(),
            "purpose": [
                "evaluate frozen algorithms on unseen chronological data",
                "measure net results after spread, commission and slippage assumptions",
                "measure drawdown, trade count, stability and data-quality failures",
            ],
        },
        "partition_rules": {
            "development_years": 2,
            "test_begins_in_year": 3,
            "overlap": False,
            "lookahead_allowed": False,
            "out_of_sample_tuning_allowed": False,
            "algorithm_freeze_required_before_test": True,
            "any_algorithm_or_parameter_change_invalidates_test_for_that_version": True,
            "point_in_time_news_macro_and_revision_checks_required": True,
        },
        "required_market_scope": {
            "symbols": list(REQUIRED_SYMBOLS),
            "timeframes": list(REQUIRED_TIMEFRAMES),
            "symbol_timeframe_series_required": len(REQUIRED_SYMBOLS) * len(REQUIRED_TIMEFRAMES),
            "provider_streams_must_remain_separate": True,
        },
        "required_data_classes": [
            "raw provider data retained immutably",
            "normalized quote/tick records with checksums and normalizer versions",
            "bid, ask, midpoint and spread data kept distinct",
            "UTC event timestamps and Nexora observation timestamps",
            "provider, broker, instrument and source-symbol provenance",
            "derived completed bars with aggregation version and coverage manifests",
            "point-in-time news, economic releases, publication/availability times and revisions",
            "gaps, duplicates, invalid quotes, outages and missing sessions reported explicitly",
        ],
        "next_gates": [
            "complete software and fixture-based tests",
            "configure each provider and separately verify connectivity",
            "ingest five years without silently filling missing data",
            "audit all required symbol/timeframe/date coverage",
            "develop only on years 1-2 and freeze the exact algorithm version",
            "run locked out-of-sample evaluation from year 3 through the selected end date",
            "review all results and operational gates before Live-Paper",
        ],
        "safety": {
            "provider_network_requests": 0,
            "historical_downloads": 0,
            "archive_writes": 0,
            "paper_orders_created": 0,
            "broker_orders_sent": 0,
            "live_trading_enabled": False,
        },
    }


def _find_spec_available(module_name: str) -> bool:
    try:
        from importlib.util import find_spec
        return find_spec(module_name) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        return False


def provider_readiness_snapshot() -> dict[str, Any]:
    """Describe local setup state without exposing secrets or contacting providers."""
    from ..core import config
    from .news_macro_connectors import provider_status as news_provider_status

    news = news_provider_status()
    mt5_enabled = bool(config.MT5_LIVE_DATA_ENABLED)
    mt5_terms = bool(config.MT5_DATA_TERMS_CONFIRMED)
    mt5_terminal = bool(str(config.MT5_TERMINAL_PATH or "").strip())
    mt5_module = _find_spec_available("MetaTrader5")
    mt5_ready = mt5_enabled and mt5_terms and mt5_terminal and mt5_module

    dukascopy_enabled = bool(config.DUKASCOPY_S3_ENABLED)
    dukascopy_terms = bool(config.DUKASCOPY_DATA_TERMS_CONFIRMED)
    boto3_available = _find_spec_available("boto3")
    dukascopy_ready = dukascopy_enabled and dukascopy_terms and boto3_available

    fred_configured = bool((news.get("fred_alfred") or {}).get("configured"))
    gdelt_configured = bool((news.get("gdelt") or {}).get("configured"))
    gkg_configured = bool((news.get("gdelt_gkg") or {}).get("configured"))
    providers = [
        {
            "provider_id": "mt5_broker_terminal", "display_name": "MetaTrader 5 broker terminal",
            "role": "Live broker-specific Forex bid/ask quotes and polling-based ticks",
            "state": "SETUP_GATES_READY_CONNECTION_NOT_TESTED" if mt5_ready else "SETUP_REQUIRED",
            "configured": mt5_enabled and mt5_terms and mt5_terminal,
            "data_terms_confirmed": mt5_terms, "adapter_installed": mt5_module,
            "connection_tested": False, "data_received": False, "credentials_verified": False,
            "next_action": "Verify local terminal, broker login and symbol mapping, then connect explicitly from Nexora.",
            "limitations": "A broker-specific OTC quote stream, not a consolidated global Forex tape.",
        },
        {
            "provider_id": "dukascopy_s3", "display_name": "Dukascopy S3 historical ticks",
            "role": "Optional historical tick acquisition",
            "state": "SETUP_GATES_READY_CREDENTIALS_UNVERIFIED" if dukascopy_ready else "DISABLED_OR_SETUP_REQUIRED",
            "configured": dukascopy_enabled and dukascopy_terms,
            "data_terms_confirmed": dukascopy_terms, "adapter_installed": boto3_available,
            "connection_tested": False, "data_received": False, "credentials_verified": False,
            "next_action": "Verify exact S3 data-use rights, AWS credential chain and Requester Pays charges before a one-day sample.",
            "limitations": "No download is triggered; setup flags do not prove credentials, access, licensing or data availability.",
        },
        {
            "provider_id": "gdelt_doc", "display_name": "GDELT DOC",
            "role": "Recent news discovery",
            "state": "NO_KEY_REQUIRED_NOT_TESTED" if gdelt_configured else "NOT_CONFIGURED",
            "configured": gdelt_configured, "connection_tested": False, "data_received": False,
            "credentials_verified": None,
            "next_action": "Use an explicit bounded sync after provider/date-window review.",
            "limitations": "Recent discovery only; first-seen timestamps are not verified publisher publication times.",
        },
        {
            "provider_id": "gdelt_gkg", "display_name": "GDELT GKG 2.1",
            "role": "Bounded historical structured news metadata",
            "state": "NO_KEY_REQUIRED_NOT_TESTED" if gkg_configured else "NOT_CONFIGURED",
            "configured": gkg_configured, "connection_tested": False, "data_received": False,
            "credentials_verified": None,
            "next_action": "Use the bounded historical importer explicitly; inspect missing/truncated-day reports.",
            "limitations": "Structured metadata, not full article text or a guaranteed-complete news archive.",
        },
        {
            "provider_id": "fred_alfred", "display_name": "FRED / ALFRED",
            "role": "US macro observations and dated vintage revisions",
            "state": "KEY_CONFIGURED_NOT_TESTED" if fred_configured else "KEY_REQUIRED",
            "configured": fred_configured, "connection_tested": False, "data_received": False,
            "credentials_verified": False,
            "next_action": "Configure NEXORA_FRED_API_KEY locally, then run a narrow series test.",
            "limitations": "Vintage availability is day-level and conservatively mapped to UTC day-end; not an exact intraday release time.",
        },
        {
            "provider_id": "timestamped_calendar_csv", "display_name": "Timestamped economic calendar CSV",
            "role": "Optional official release/calendar facts", "state": "MANUAL_IMPORT_AVAILABLE",
            "configured": True, "connection_tested": None, "data_received": False,
            "credentials_verified": None,
            "next_action": "Import only a source file containing verified timezone-aware availability timestamps.",
            "limitations": "A scheduled observation date is not treated as proof of publication time.",
        },
    ]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "providers": providers,
        "interpretation": (
            "Configured means local setup flags or a required key are present. "
            "It does not mean the provider is connected, licensed, reachable or has returned data."
        ),
        "safety": {
            "network_requests": 0, "provider_connections_attempted": 0,
            "historical_downloads": 0, "archive_writes": 0,
            "secrets_returned": False, "broker_orders_sent": 0,
            "live_trading_enabled": False,
        },
    }


def _normalise_utc_timestamp(value: Any, field: str, *, required: bool) -> str | None:
    if value is None or value == "":
        if required:
            raise ValueError(f"{field} is required and must include an explicit timezone")
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    else:
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def normalize_market_event(record: Mapping[str, Any]) -> dict[str, Any]:
    """Validate one quote event and return the common provenance contract."""
    if not isinstance(record, Mapping):
        raise ValueError("market event must be a mapping")
    provider_id = str(record.get("provider_id") or "").strip()
    symbol = str(record.get("symbol") or "").upper().replace("/", "").strip()
    broker_label = str(record.get("broker_label") or "").strip()
    source_symbol = str(record.get("source_symbol") or symbol).strip()
    if not provider_id:
        raise ValueError("provider_id is required")
    if symbol not in REQUIRED_SYMBOLS:
        raise ValueError(f"Unsupported Nexora Forex symbol: {symbol or '(blank)'}")
    if not source_symbol:
        raise ValueError("source_symbol is required")
    event_ms = record.get("event_ts_ms")
    if isinstance(event_ms, bool):
        raise ValueError("event_ts_ms must be a positive integer UTC epoch in milliseconds")
    try:
        event_ms_int = int(event_ms)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("event_ts_ms must be a positive integer UTC epoch in milliseconds") from exc
    if event_ms_int <= 0 or str(event_ms).strip() not in {str(event_ms_int), f"{event_ms_int}.0"}:
        raise ValueError("event_ts_ms must be a positive integer UTC epoch in milliseconds")

    observed_at = _normalise_utc_timestamp(record.get("observed_at"), "observed_at", required=True)
    source_available_at = _normalise_utc_timestamp(record.get("source_available_at"), "source_available_at", required=False)
    public_available_at = _normalise_utc_timestamp(record.get("public_available_at"), "public_available_at", required=False)
    availability_kind = str(record.get("availability_kind") or "NEXORA_OBSERVED").upper()
    allowed_kinds = {"NEXORA_OBSERVED", "SOURCE_RECONSTRUCTED", "PUBLIC_INFORMATION_REPLAY"}
    if availability_kind not in allowed_kinds:
        raise ValueError("availability_kind must be NEXORA_OBSERVED, SOURCE_RECONSTRUCTED or PUBLIC_INFORMATION_REPLAY")
    if availability_kind == "SOURCE_RECONSTRUCTED" and not source_available_at:
        raise ValueError("SOURCE_RECONSTRUCTED requires source_available_at")
    if availability_kind == "PUBLIC_INFORMATION_REPLAY" and not public_available_at:
        raise ValueError("PUBLIC_INFORMATION_REPLAY requires verified public_available_at")

    try:
        bid = float(record.get("bid"))
        ask = float(record.get("ask"))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("bid and ask must be finite positive quote prices") from exc
    if not (math.isfinite(bid) and math.isfinite(ask) and bid > 0 and ask >= bid):
        raise ValueError("bid and ask must be finite positive prices with ask >= bid")

    return {
        "schema_version": "nexora.market-event.v1", "event_type": "QUOTE",
        "provider_id": provider_id, "broker_label": broker_label or None,
        "symbol": symbol, "source_symbol": source_symbol,
        "event_ts_ms": event_ms_int,
        "event_time_utc": datetime.fromtimestamp(event_ms_int / 1000, tz=timezone.utc).isoformat(),
        "observed_at_utc": observed_at,
        "source_available_at_utc": source_available_at,
        "public_available_at_utc": public_available_at,
        "availability_kind": availability_kind,
        "bid": bid, "ask": ask, "mid": (bid + ask) / 2.0,
        "spread": ask - bid,
        "timestamp_semantics": str(record.get("timestamp_semantics") or "SOURCE_EVENT_TIMESTAMP"),
    }


def assert_single_source_stream(records: Sequence[Mapping[str, Any]]) -> tuple[str, str | None]:
    """Refuse to aggregate quote records from different provider/broker streams."""
    if not records:
        raise ValueError("At least one quote record is required")
    identities = {
        (str(item.get("provider_id") or "").strip(), str(item.get("broker_label") or "").strip() or None)
        for item in records
    }
    if any(not provider for provider, _ in identities):
        raise ValueError("Every quote record must identify its provider_id")
    if len(identities) != 1:
        raise ValueError("Cannot combine different provider/broker source streams")
    return next(iter(identities))


def combine_timeframe_councils(snapshots: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Combine existing strategy-council snapshots without creating orders."""
    if len(snapshots) < 2 or len(snapshots) > 5:
        raise ValueError("Select between two and five timeframes")
    frames = [str(item.get("timeframe") or "") for item in snapshots]
    if len(set(frames)) != len(frames):
        raise ValueError("Timeframe council snapshots must be unique")
    if any(frame not in REQUIRED_TIMEFRAMES for frame in frames):
        raise ValueError("One or more council snapshots use an unsupported timeframe")

    safe = {"paper_orders_created": 0, "broker_orders_sent": 0, "live_trading_enabled": False}
    if not all(bool(item.get("active_adapter_connected")) for item in snapshots):
        return {"status": "NO_ACTIVE_SOURCE", "items": [], "timeframes": frames,
                "reason": "A connected, active quote source is required for every selected timeframe.", "safety": safe}

    identities = {
        (str(item.get("source_provider_id") or "").strip(), str(item.get("source_broker_label") or "").strip() or None)
        for item in snapshots
    }
    if any(not provider for provider, _ in identities):
        return {"status": "SOURCE_IDENTITY_INCOMPLETE", "items": [], "timeframes": frames,
                "reason": "Provider and broker identity must be present on every selected timeframe.", "safety": safe}
    if len(identities) != 1:
        return {"status": "SOURCE_MISMATCH", "items": [], "timeframes": frames,
                "reason": "Timeframe snapshots belong to different provider/broker streams; source blending is blocked.", "safety": safe}

    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for snapshot in snapshots:
        timeframe = str(snapshot["timeframe"])
        for evaluation in snapshot.get("evaluations") or []:
            candidate = evaluation.get("candidate") or {}
            symbol = str(evaluation.get("symbol") or candidate.get("symbol") or "").upper()
            strategy_id = str(candidate.get("strategy_id") or "")
            direction = str(candidate.get("direction") or "").upper()
            if not symbol or not strategy_id or direction not in {"LONG", "SHORT"}:
                continue
            key = (symbol, strategy_id, direction)
            row = grouped.setdefault(key, {
                "symbol": symbol, "strategy_id": strategy_id, "direction": direction,
                "observed_timeframes": [], "supporting_timeframes": [],
                "rejection_reasons": [], "rule_strength_values": [],
            })
            row["observed_timeframes"].append(timeframe)
            if bool(evaluation.get("qualified_for_risk_review")):
                row["supporting_timeframes"].append(timeframe)
                try:
                    strength = float(candidate.get("signal_strength"))
                    if math.isfinite(strength):
                        row["rule_strength_values"].append(strength)
                except (TypeError, ValueError, OverflowError):
                    pass
            else:
                reason = str(evaluation.get("decision_reason") or "Not qualified by that timeframe's council.")
                if reason not in row["rejection_reasons"]:
                    row["rejection_reasons"].append(reason)

    results = []
    for row in grouped.values():
        supporting = sorted(set(row["supporting_timeframes"]), key=frames.index)
        higher_support = sorted(set(supporting).intersection(HIGHER_TIMEFRAMES), key=frames.index)
        eligible = len(supporting) >= 2 and bool(higher_support)
        values = row["rule_strength_values"]
        results.append({
            **row,
            "observed_timeframes": sorted(set(row["observed_timeframes"]), key=frames.index),
            "supporting_timeframes": supporting,
            "higher_timeframe_support": higher_support,
            "support_count": len(supporting),
            "average_rule_strength": sum(values) / len(values) if values else None,
            "decision": "CONFLUENT_FOR_RISK_REVIEW" if eligible else "NO_TRADE",
            "decision_reason": (
                "At least two timeframe councils qualify this candidate, including a higher timeframe; separate portfolio risk approval remains required."
                if eligible else
                "Insufficient aligned timeframe support; require at least two supporting timeframes including 1h, 4h or 1d."
            ),
            "execution": "NOT_SUBMITTED",
        })
    results.sort(key=lambda item: (
        item["decision"] == "CONFLUENT_FOR_RISK_REVIEW", item["support_count"],
        item["average_rule_strength"] if item["average_rule_strength"] is not None else -1.0,
    ), reverse=True)
    qualified = sum(item["decision"] == "CONFLUENT_FOR_RISK_REVIEW" for item in results)
    return {
        "status": "CONFLUENCE_AVAILABLE" if qualified else "NO_TRADE",
        "computed_at": datetime.now(timezone.utc).isoformat(), "timeframes": frames,
        "source_identity": {"provider_id": next(iter(identities))[0], "broker_label": next(iter(identities))[1]},
        "candidate_count": len(results), "confluent_count": qualified,
        "ranking_basis": "number of qualifying timeframes, higher-timeframe participation and mean existing rule strength; not a probability, expected return or profitability estimate",
        "items": results,
        "safety": safe,
    }
