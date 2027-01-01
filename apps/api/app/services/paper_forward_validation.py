"""Evidence report for closed live-paper trades; never approves real execution."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from ..core.database import db_session
from .automation_store import save_forward_assessment
from .live_paper import _ensure_schema


def calculate_forward_metrics(closed_positions: list[dict[str, Any]],
                              minimum_trades: int = 30,
                              minimum_active_days: int = 10) -> dict[str, Any]:
    rows = []
    for item in closed_positions:
        try:
            quantity = float(item["quantity_units"])
            entry = float(item["entry_price"])
            net = float(item["net_pnl"])
            closed_at = str(item["closed_at"])
            opened_at = str(item["opened_at"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        notional = quantity * entry
        if not all(math.isfinite(value) for value in (quantity, entry, net, notional)) or quantity <= 0 or entry <= 0 or notional <= 0:
            continue
        parsed = datetime.fromisoformat(closed_at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        rows.append({
            "position_id": str(item.get("position_id") or ""),
            "symbol": str(item.get("symbol") or ""),
            "side": str(item.get("side") or ""),
            "opened_at": opened_at,
            "closed_at": parsed.astimezone(timezone.utc).isoformat(),
            "net_pnl_quote_units": net,
            "return_bps_on_entry_notional": net / notional * 10000.0,
            "quote_currency": str(item.get("quote_currency") or "PAIR_QUOTE_CURRENCY"),
        })
    rows.sort(key=lambda row: (row["closed_at"], row["position_id"]))
    wins = [row for row in rows if row["return_bps_on_entry_notional"] > 0]
    losses = [row for row in rows if row["return_bps_on_entry_notional"] < 0]
    sum_wins = sum(row["return_bps_on_entry_notional"] for row in wins)
    sum_losses = abs(sum(row["return_bps_on_entry_notional"] for row in losses))
    dates = sorted({row["closed_at"][:10] for row in rows})
    index_value = 10000.0
    peak = index_value
    maximum_drawdown = 0.0
    normalized_curve = [{"closed_at": None, "index_value": index_value, "drawdown_pct": 0.0}]
    for row in rows:
        # Equal-weight per-trade index; it is deliberately not a broker account equity curve.
        factor = 1.0 + row["return_bps_on_entry_notional"] / 10000.0
        index_value = max(0.0, index_value * factor)
        peak = max(peak, index_value)
        drawdown = (peak - index_value) / peak * 100.0 if peak > 0 else 0.0
        maximum_drawdown = max(maximum_drawdown, drawdown)
        normalized_curve.append({"closed_at": row["closed_at"], "index_value": round(index_value, 6),
                                 "drawdown_pct": round(drawdown, 6)})
    count = len(rows)
    active_days = len(dates)
    expectancy = sum(row["return_bps_on_entry_notional"] for row in rows) / count if count else 0.0
    profit_factor = sum_wins / sum_losses if sum_losses > 0 else None
    if count < minimum_trades or active_days < minimum_active_days:
        status = "INSUFFICIENT_EVIDENCE"
    elif expectancy <= 0 or (profit_factor is not None and profit_factor < 1.10) or maximum_drawdown > 20.0:
        status = "NOT_READY_FOR_FURTHER_PROMOTION"
    else:
        status = "PAPER_REVIEW_CANDIDATE"
    by_symbol = defaultdict(list)
    for row in rows:
        by_symbol[row["symbol"]].append(row)
    symbol_metrics = []
    for symbol, values in sorted(by_symbol.items()):
        positive = [x["return_bps_on_entry_notional"] for x in values if x["return_bps_on_entry_notional"] > 0]
        negative = [x["return_bps_on_entry_notional"] for x in values if x["return_bps_on_entry_notional"] < 0]
        symbol_metrics.append({
            "symbol": symbol,
            "closed_trade_count": len(values),
            "win_rate_pct": round(len(positive) / len(values) * 100.0, 4),
            "expectancy_bps": round(sum(x["return_bps_on_entry_notional"] for x in values) / len(values), 6),
            "profit_factor": round(sum(positive) / abs(sum(negative)), 6) if negative else None,
        })
    return {
        "status": status,
        "closed_trade_count": count,
        "active_days_with_closes": active_days,
        "win_rate_pct": round(len(wins) / count * 100.0, 4) if count else 0.0,
        "expectancy_bps_per_trade": round(expectancy, 6),
        "profit_factor": round(profit_factor, 6) if profit_factor is not None else None,
        "normalized_equal_weight_max_drawdown_pct": round(maximum_drawdown, 6),
        "normalized_equal_weight_index": round(index_value, 6),
        "minimum_evidence": {"closed_trades": minimum_trades, "active_days": minimum_active_days},
        "per_symbol": symbol_metrics,
        "normalized_curve": normalized_curve,
        "trades": rows[-500:],
        "interpretation": "This report is paper-forward evidence only. It is not a broker account, real account equity curve, USD portfolio P&L, calibrated win probability or permission to enable real trading.",
    }


def assess_paper_forward(*, minimum_trades: int = 30, minimum_active_days: int = 10,
                         provider_id: str | None = None, broker_label: str | None = None,
                         persist: bool = True) -> dict[str, Any]:
    if not 1 <= int(minimum_trades) <= 10000:
        raise ValueError("minimum_trades must be between 1 and 10000")
    if not 1 <= int(minimum_active_days) <= 3650:
        raise ValueError("minimum_active_days must be between 1 and 3650")
    _ensure_schema()
    with db_session() as conn:
        query = """SELECT position_id,symbol,side,quantity_units,entry_price,net_pnl,opened_at,closed_at
                   FROM live_paper_positions WHERE status='CLOSED' AND closed_at IS NOT NULL"""
        args: list[Any] = []
        if provider_id:
            query += " AND provider_id=?"
            args.append(provider_id)
        if broker_label:
            query += " AND broker_label=?"
            args.append(broker_label)
        query += " ORDER BY closed_at,position_id"
        rows = [dict(row) for row in conn.execute(query, args).fetchall()]
    report = calculate_forward_metrics(rows, int(minimum_trades), int(minimum_active_days))
    report["source_filter"] = {"provider_id": provider_id, "broker_label": broker_label}
    report["sample_scope"] = "closed positions from the local simulated live-paper ledger"
    if persist:
        report["assessment_id"] = save_forward_assessment(report, provider_id, broker_label)
        report["created_at"] = datetime.now(timezone.utc).isoformat()
    report["live_trading_enabled"] = False
    return report
