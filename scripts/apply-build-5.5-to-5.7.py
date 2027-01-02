from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

BASELINE = "29ac845e8543ea6ae03a96c5940cc4f92bbf7b0a"
RELEASE = "Nexora Builds 5.5.0-5.7.0 Unified Live-Paper Risk and Protection"
ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    target = ROOT / path
    if not target.is_file():
        raise RuntimeError(f"Required baseline file is missing: {path}")
    return target.read_text(encoding="utf-8")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    if old not in text:
        raise RuntimeError(f"Could not locate expected baseline marker: {label}")
    if text.count(old) != 1:
        raise RuntimeError(f"Expected exactly one baseline marker for {label}; found {text.count(old)}")
    return text.replace(old, new, 1)


def replace_to_eof(text: str, marker: str, replacement: str, label: str) -> str:
    if marker not in text:
        if replacement.strip() in text:
            return text
        raise RuntimeError(f"Could not locate expected function marker: {label}")
    return text[:text.index(marker)] + replacement


def patch_currency_exposure(text: str) -> str:
    new_function = '''def currency_exposure_snapshot() -> dict[str, Any]:
    """Return combined legacy and unified Live-Paper currency exposure."""
    from .unified_paper_risk import unified_currency_exposure_snapshot

    return unified_currency_exposure_snapshot()
'''
    return replace_to_eof(
        text,
        "def currency_exposure_snapshot() -> dict[str, Any]:",
        new_function,
        "currency_exposure_snapshot",
    )


def patch_portfolio_risk(text: str) -> str:
    text = replace_once(
        text,
        '    return {\n        "mode": "LIVE_PAPER_ONLY",\n',
        '    from .paper_currency_exposure import currency_exposure_snapshot\n    return {\n        "mode": "LIVE_PAPER_ONLY",\n',
        "local currency exposure import inside snapshot function",
    )
    text = replace_once(
        text,
        '        "pending_entries": pending,\n        "live_trading_enabled": False,\n',
        '        "pending_entries": pending,\n        "currency_exposure": currency_exposure_snapshot(),\n        "live_trading_enabled": False,\n',
        "portfolio risk snapshot currency exposure",
    )
    text = replace_once(
        text,
        '            "Counts positions and unfilled entry orders; does not convert currency exposures into a common account currency.",\n',
        '            "Concentration counters count positions and unfilled entry orders; marked signed currency balances are reported separately in currency_exposure.",\n',
        "portfolio risk limitation currency exposure wording",
    )
    return text


def patch_circuit_breakers(text: str) -> str:
    schema_anchor = '''CREATE TRIGGER IF NOT EXISTS live_paper_realized_risk_events_no_delete
    BEFORE DELETE ON live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'live_paper_realized_risk_events are append-only'); END;
"""
'''
    schema_extension = '''CREATE TRIGGER IF NOT EXISTS live_paper_realized_risk_events_no_delete
    BEFORE DELETE ON live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'live_paper_realized_risk_events are append-only'); END;
CREATE TABLE IF NOT EXISTS unified_live_paper_realized_risk_events (
    event_id TEXT PRIMARY KEY,
    fill_id TEXT NOT NULL UNIQUE,
    position_id TEXT NOT NULL,
    closed_at TEXT NOT NULL,
    symbol TEXT NOT NULL,
    quote_currency TEXT NOT NULL,
    net_pnl_quote REAL NOT NULL,
    quote_to_usd_rate REAL,
    net_pnl_usd REAL,
    conversion_status TEXT NOT NULL,
    conversion_symbol TEXT,
    conversion_tick_id TEXT,
    conversion_event_time TEXT,
    conversion_error TEXT
);
CREATE INDEX IF NOT EXISTS idx_unified_live_paper_realized_risk_time
    ON unified_live_paper_realized_risk_events(closed_at,position_id,fill_id);
CREATE TRIGGER IF NOT EXISTS unified_live_paper_realized_risk_events_no_update
    BEFORE UPDATE ON unified_live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'unified_live_paper_realized_risk_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS unified_live_paper_realized_risk_events_no_delete
    BEFORE DELETE ON unified_live_paper_realized_risk_events
    BEGIN SELECT RAISE(ABORT, 'unified_live_paper_realized_risk_events are append-only'); END;
"""
'''
    text = replace_once(text, schema_anchor, schema_extension, "append-only unified realized-risk schema")

    helper_anchor = "def _read_policy(conn) -> dict[str, Any] | None:\n"
    helper = '''def record_unified_realized_fill(*, conn, fill_id: str, position,
                                  net_pnl_quote: float, close_quote: dict[str, Any],
                                  quote_reader: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    """Append realized USD P&L for one unified Live-Paper exit fill.

    One event is stored per exit fill so partial reductions affect daily-loss and
    drawdown checks immediately. The caller allocates entry commission to the
    exited quantity before calling this function.
    """
    instrument = get_instrument(str(position["symbol"]))
    if instrument is None:
        quote_currency = "UNKNOWN"
        conversion_status = "UNAVAILABLE"
        conversion_error = "Unknown instrument"
        conversion_symbol = None
        rate = None
        pnl_usd = None
        conversion_tick_id = None
        conversion_event_time = None
    else:
        quote_currency = str(instrument["quote"]).upper()
        conversion_symbol = None if quote_currency == "USD" else f"USD{quote_currency}"
        rate = 1.0
        conversion_tick_id = None
        conversion_event_time = None
        conversion_status = "VALID"
        conversion_error = None
        try:
            if conversion_symbol:
                if conversion_symbol == str(position["symbol"]).upper():
                    conversion_quote = close_quote
                else:
                    conversion_quote = quote_reader(
                        conn, conversion_symbol, close_quote["provider_id"], close_quote["broker_label"]
                    )
                mid = (float(conversion_quote["bid"]) + float(conversion_quote["ask"])) / 2.0
                if not math.isfinite(mid) or mid <= 0:
                    raise ValueError("USD cross quote has an invalid mid-price")
                rate = 1.0 / mid
                conversion_tick_id = conversion_quote.get("tick_id")
                conversion_event_time = conversion_quote.get("event_time")
            pnl_usd = float(net_pnl_quote) * rate
            if not math.isfinite(pnl_usd):
                raise ValueError("Converted P&L is non-finite")
        except Exception as exc:
            conversion_status = "UNAVAILABLE"
            conversion_error = str(exc)[:500]
            rate = None
            pnl_usd = None

    closed_at = _iso()
    conn.execute(
        """INSERT INTO unified_live_paper_realized_risk_events
           (event_id,fill_id,position_id,closed_at,symbol,quote_currency,net_pnl_quote,
            quote_to_usd_rate,net_pnl_usd,conversion_status,conversion_symbol,
            conversion_tick_id,conversion_event_time,conversion_error)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (str(uuid4()), str(fill_id), str(position["position_id"]), closed_at,
         str(position["symbol"]), quote_currency, float(net_pnl_quote), rate, pnl_usd,
         conversion_status, conversion_symbol or "USD", conversion_tick_id,
         conversion_event_time, conversion_error),
    )
    return {"fill_id": str(fill_id), "conversion_status": conversion_status,
            "net_pnl_usd": pnl_usd, "quote_currency": quote_currency,
            "quote_to_usd_rate": rate, "conversion_error": conversion_error}


'''
    text = replace_once(text, helper_anchor, helper + helper_anchor, "unified realized-fill recorder")

    legacy_query = '''    events = [dict(row) for row in conn.execute(
        "SELECT * FROM live_paper_realized_risk_events WHERE closed_at>=? ORDER BY closed_at,event_id",
        (policy["baseline_at"],),
    ).fetchall()]
'''
    combined_query = legacy_query + '''    events.extend(dict(row) for row in conn.execute(
        "SELECT * FROM unified_live_paper_realized_risk_events WHERE closed_at>=? ORDER BY closed_at,event_id",
        (policy["baseline_at"],),
    ).fetchall())
'''
    text = replace_once(text, legacy_query, combined_query, "combined realized-risk query")

    recent_anchor = '''        recent = [dict(row) for row in conn.execute(
            "SELECT * FROM live_paper_realized_risk_events ORDER BY closed_at DESC LIMIT 30"
        ).fetchall()]
        status = evaluate_paper_circuit_breakers(conn=conn)
'''
    recent_combined = '''        recent = [dict(row) for row in conn.execute(
            "SELECT * FROM live_paper_realized_risk_events ORDER BY closed_at DESC LIMIT 30"
        ).fetchall()]
        recent.extend(dict(row) for row in conn.execute(
            "SELECT * FROM unified_live_paper_realized_risk_events ORDER BY closed_at DESC LIMIT 30"
        ).fetchall())
        recent = sorted(recent, key=lambda item: (str(item.get("closed_at") or ""),
                                                   str(item.get("event_id") or "")), reverse=True)[:30]
        status = evaluate_paper_circuit_breakers(conn=conn)
'''
    return replace_once(text, recent_anchor, recent_combined, "combined realized-risk audit history")


def patch_unified_paper(text: str) -> str:
    text = replace_once(text, 'PAPER_ENGINE_VERSION = "5.4.0"', 'PAPER_ENGINE_VERSION = "5.7.0"', "paper engine version")
    text = replace_once(text, '            if position_id:\n                position = conn.execute(\n                    "SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)\n                ).fetchone()\n', '            if position_id:\n                prior_exit = conn.execute(\n                    "SELECT fill_id FROM paper_engine_fills WHERE position_id=? AND fill_type=\'EXIT\' LIMIT 1",\n                    (position_id,),\n                ).fetchone()\n                if prior_exit:\n                    raise ValueError(\n                        "A partially filled entry cannot receive additional fills after its position has been reduced; cancel the remaining entry quantity first."\n                    )\n                position = conn.execute(\n                    "SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)\n                ).fetchone()\n', "prevent entry remainder after position reduction")
    source_anchor = '''    source = _live_source() if mode == "LIVE_PAPER" else None

    with db_session() as conn:
'''
    source_replacement = '''    source = _live_source() if mode == "LIVE_PAPER" else None
    if mode == "LIVE_PAPER" and current["purpose"] == "EXIT":
        from .paper_circuit_breakers import ensure_circuit_schema
        ensure_circuit_schema()

    with db_session() as conn:
'''
    text = replace_once(text, source_anchor, source_replacement, "ensure risk schema before Live-Paper exit transaction")

    fill_anchor = '''        conn.execute(
            """UPDATE paper_engine_orders SET filled_quantity=?,average_fill_price=?,status=?,
'''
    fill_extension = '''        if order["purpose"] == "EXIT" and order["mode"] == "LIVE_PAPER":
            from .paper_circuit_breakers import record_unified_realized_fill
            from .live_paper import _quote as read_live_quote
            original_quantity = float(position["quantity_units"])
            if original_quantity <= 0:
                raise ValueError("Cannot allocate entry commission from a non-positive original quantity.")
            allocated_entry_commission = float(position["entry_commission"]) * quantity / original_quantity
            net_realized_quote = float(gross) - float(commission) - allocated_entry_commission
            risk_close_quote = {**live_quote, "tick_id": live_quote.get("quote_id")}
            record_unified_realized_fill(
                conn=conn,
                fill_id=fill_id,
                position=dict(position),
                net_pnl_quote=net_realized_quote,
                close_quote=risk_close_quote,
                quote_reader=lambda db_conn, conversion_symbol, provider_id, broker_label: read_live_quote(
                    db_conn, conversion_symbol, provider_id, broker_label
                ),
            )

        conn.execute(
            """UPDATE paper_engine_orders SET filled_quantity=?,average_fill_price=?,status=?,
'''
    text = replace_once(text, fill_anchor, fill_extension, "record unified Live-Paper realized exit fill")

    signature = '''def close_paper_position(*, position_id: str, quantity_units: float | None = None,
                         idempotency_key: str, quote: dict | None = None) -> dict:
'''
    signature_new = '''def close_paper_position(*, position_id: str, quantity_units: float | None = None,
                         idempotency_key: str, quote: dict | None = None,
                         slippage_bps_per_side: float = 0.5,
                         commission_bps_per_side: float = 2.0,
                         decision_time: str | None = None) -> dict:
'''
    text = replace_once(text, signature, signature_new, "close-paper-position configurable simulated costs")
    decision_anchor = '''        idempotency_key=order_key,decision_time=(quote or {}).get("event_time") or utc_now(),
'''
    decision_replacement = '''        idempotency_key=order_key,
        decision_time=decision_time or (quote or {}).get("event_time") or utc_now(),
'''
    text = replace_once(text, decision_anchor, decision_replacement, "stable close decision time for idempotent retry")
    costs = '''        commission_bps_per_side=2.0,slippage_bps_per_side=0.5,
'''
    costs_new = '''        commission_bps_per_side=commission_bps_per_side,
        slippage_bps_per_side=slippage_bps_per_side,
'''
    return replace_once(text, costs, costs_new, "close-paper-position cost propagation")


def patch_protection_monitor(text: str) -> str:
    imports = '''from .live_paper import _current_source
from .paper_protection import check_and_execute_protection, list_protections
'''
    imports_new = '''from pathlib import Path

from ..core.database import db_session
from .live_paper import _current_source, _quote
from .paper_protection import check_and_execute_protection, list_protections, protection_trigger
'''
    text = replace_once(text, imports, imports_new, "unified protection monitor imports")

    start = text.index("def check_all_protections(*, slippage_bps: float,") if "def check_all_protections(*, slippage_bps: float," in text else -1
    end_marker = "\n\nclass PaperProtectionMonitor:"
    if start < 0:
        if "def _list_unified_protections" in text and "ledger\": \"UNIFIED_PAPER_ENGINE\"" in text:
            return text
        raise RuntimeError("Could not locate check_all_protections for unified monitor integration")
    end = text.index(end_marker, start)
    block = '''def _list_unified_protections() -> list[dict[str, Any]]:
    """List open shared-ledger Live-Paper positions with protective levels."""
    from ..core.config import DB_PATH

    if not Path(DB_PATH).exists():
        return []
    from .unified_paper import _ensure_schema

    _ensure_schema()
    with db_session() as conn:
        rows = conn.execute(
            """SELECT position_id,symbol,side,open_quantity_units,provider_id,broker_label,
                      stop_loss_price,take_profit_price,status
               FROM paper_engine_positions
               WHERE mode='LIVE_PAPER' AND status='PROTECTED' AND open_quantity_units>0
                 AND (stop_loss_price IS NOT NULL OR take_profit_price IS NOT NULL)
               ORDER BY opened_at,position_id"""
        ).fetchall()
    return [dict(row) for row in rows]


def _close_unified_paper_position(*, position_id: str, idempotency_key: str,
                                  slippage_bps: float,
                                  commission_bps_per_side: float,
                                  decision_time: str) -> dict[str, Any]:
    from .unified_paper import close_paper_position

    return close_paper_position(
        position_id=position_id,
        idempotency_key=idempotency_key,
        slippage_bps_per_side=slippage_bps,
        commission_bps_per_side=commission_bps_per_side,
        decision_time=decision_time,
    )


def _record_unified_protection_event(*, order_id: str | None, position_id: str,
                                     event_type: str, event_time: str,
                                     payload: dict[str, Any]) -> None:
    from .unified_paper import _event

    with db_session() as conn:
        _event(
            conn, order_id=order_id, position_id=position_id, mode="LIVE_PAPER",
            event_type=event_type, event_time=event_time, payload=payload,
        )


def _check_unified_protection(*, item: dict[str, Any], slippage_bps: float,
                              commission_bps_per_side: float) -> dict[str, Any]:
    source = _current_source()
    if source is None:
        raise ValueError("Connect the original MT5 broker before checking unified Live-Paper protection")
    if (str(item.get("provider_id") or ""), str(item.get("broker_label") or "")) != source:
        raise ValueError("Reconnect the original provider and broker source for this protected unified position")
    with db_session() as conn:
        quote = _quote(conn, str(item["symbol"]), *source)
    trigger = protection_trigger(
        side=str(item["side"]), bid=float(quote["bid"]), ask=float(quote["ask"]),
        stop_loss_price=item.get("stop_loss_price"),
        take_profit_price=item.get("take_profit_price"),
    )
    if not trigger["triggered"]:
        return {
            "triggered": False,
            "reason": None,
            "position_id": item["position_id"],
            "executable_price": trigger["executable_price"],
            "price_side": trigger["price_side"],
            "quote_tick_id": quote.get("tick_id"),
            "quote_age_seconds": quote.get("age_seconds"),
            "live_trading_enabled": False,
        }

    decision_time = str(quote.get("event_time") or "")
    if not decision_time:
        raise ValueError("The protective trigger quote has no event timestamp; close was not submitted.")
    import hashlib
    reason = str(trigger["reason"])
    key = "unified-protection-" + hashlib.sha256(
        f"{item['position_id']}:{reason}".encode("utf-8")
    ).hexdigest()[:48]
    closed = _close_unified_paper_position(
        position_id=str(item["position_id"]),
        idempotency_key=key,
        slippage_bps=slippage_bps,
        commission_bps_per_side=commission_bps_per_side,
        decision_time=decision_time,
    )
    _record_unified_protection_event(
        order_id=(closed.get("order") or {}).get("order_id"),
        position_id=str(item["position_id"]),
        event_type=f"PROTECTION_{reason}",
        event_time=str(quote.get("event_time") or datetime.now(timezone.utc).isoformat()),
        payload={
            "symbol": item["symbol"], "trigger_price": trigger["executable_price"],
            "price_side": trigger["price_side"], "trigger_quote_tick_id": quote.get("tick_id"),
            "slippage_bps": slippage_bps,
            "commission_bps_per_side": commission_bps_per_side,
            "fill_id": (closed.get("fill") or {}).get("fill_id"),
        },
    )
    return {
        "triggered": True,
        "reason": reason,
        "trigger_price": trigger["executable_price"],
        "price_side": trigger["price_side"],
        "trigger_quote_tick_id": quote.get("tick_id"),
        "order": closed.get("order"),
        "fill": closed.get("fill"),
        "position": closed.get("position"),
        "simulated_only": True,
        "live_trading_enabled": False,
    }


def check_all_protections(*, slippage_bps: float,
                          commission_bps_per_side: float) -> dict[str, Any]:
    """Check active legacy and unified Live-Paper protections once."""
    slip = _validate_cost("slippage_bps", slippage_bps)
    commission = _validate_cost("commission_bps_per_side", commission_bps_per_side)
    with _SWEEP_LOCK:
        legacy_active = [item for item in list_protections().get("items", [])
                         if item.get("protection_status") == "ACTIVE"]
        unified_active = _list_unified_protections()
        results: list[dict[str, Any]] = []
        for item in legacy_active:
            position_id = str(item["position_id"])
            try:
                result = check_and_execute_protection(
                    position_id=position_id,
                    slippage_bps=slip,
                    commission_bps_per_side=commission,
                )
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "ledger": "LEGACY_LIVE_PAPER",
                    "status": "TRIGGERED" if result.get("triggered") else "CHECKED",
                    "result": result,
                })
            except Exception as exc:
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "ledger": "LEGACY_LIVE_PAPER",
                    "status": "ERROR",
                    "error": str(exc)[:500],
                })
        for item in unified_active:
            position_id = str(item["position_id"])
            try:
                result = _check_unified_protection(
                    item=item,
                    slippage_bps=slip,
                    commission_bps_per_side=commission,
                )
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "ledger": "UNIFIED_PAPER_ENGINE",
                    "status": "TRIGGERED" if result.get("triggered") else "CHECKED",
                    "result": result,
                })
            except Exception as exc:
                results.append({
                    "position_id": position_id,
                    "symbol": item.get("symbol"),
                    "ledger": "UNIFIED_PAPER_ENGINE",
                    "status": "ERROR",
                    "error": str(exc)[:500],
                })
        triggered = sum(row["status"] == "TRIGGERED" for row in results)
        errors = sum(row["status"] == "ERROR" for row in results)
        return {
            "status": "PARTIAL" if errors else "COMPLETE",
            "protected_position_count": len(legacy_active) + len(unified_active),
            "legacy_protected_position_count": len(legacy_active),
            "unified_protected_position_count": len(unified_active),
            "checked_count": len(results) - errors,
            "triggered_count": triggered,
            "error_count": errors,
            "results": results,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "simulated_only": True,
            "live_trading_enabled": False,
        }
'''
    text = text[:start] + block + text[end:]

    start_active = '''        active = [item for item in list_protections().get("items", [])
                  if item.get("protection_status") == "ACTIVE"
                  and str(item.get("broker_label") or "") == source[1]]
        if not active:
'''
    start_active_new = '''        active = [item for item in list_protections().get("items", [])
                  if item.get("protection_status") == "ACTIVE"
                  and str(item.get("broker_label") or "") == source[1]]
        unified_active = [item for item in _list_unified_protections()
                          if (str(item.get("provider_id") or ""),
                              str(item.get("broker_label") or "")) == source]
        if not active and not unified_active:
'''
    return replace_once(text, start_active, start_active_new, "monitor start checks both ledgers")


def git_blob_sha(path: Path) -> str:
    data = path.read_bytes()
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def main() -> int:
    overlay_paths = [
        "apps/api/app/services/unified_paper_risk.py",
        "tests/test_unified_paper_risk.py",
        "tests/test_unified_realized_risk.py",
        "tests/test_unified_protection_monitor.py",
        "tests/test_paper_protection_monitor.py",
        "docs/DEVELOPMENT_WORKFLOW.md",
        "docs/BUILDS_5.5_TO_5.7_PORTFOLIO_RISK.md",
        "README-BUILDS-5.5-5.7.txt",
    ]
    for path in overlay_paths:
        if not (ROOT / path).is_file():
            raise RuntimeError(f"Overlay file is missing. Extract the complete ZIP first: {path}")

    updates: dict[str, str] = {}
    updates["apps/api/app/services/paper_currency_exposure.py"] = patch_currency_exposure(
        read("apps/api/app/services/paper_currency_exposure.py")
    )
    updates["apps/api/app/services/portfolio_risk.py"] = patch_portfolio_risk(
        read("apps/api/app/services/portfolio_risk.py")
    )
    updates["apps/api/app/services/paper_circuit_breakers.py"] = patch_circuit_breakers(
        read("apps/api/app/services/paper_circuit_breakers.py")
    )
    updates["apps/api/app/services/unified_paper.py"] = patch_unified_paper(
        read("apps/api/app/services/unified_paper.py")
    )
    updates["apps/api/app/services/paper_protection_monitor.py"] = patch_protection_monitor(
        read("apps/api/app/services/paper_protection_monitor.py")
    )

    protection_tests = read("tests/test_paper_protection_monitor.py")
    fixture = "\n\n@pytest.fixture(autouse=True)\ndef isolate_unified_protection_ledger(monkeypatch):\n    # Service-unit tests must not read or mutate the operator's local .data database.\n    monkeypatch.setattr(monitor, \"_list_unified_protections\", lambda: [])\n"
    if "def isolate_unified_protection_ledger" not in protection_tests:
        protection_tests = replace_once(
            protection_tests,
            "from apps.api.app.services import paper_protection_monitor as monitor\n",
            "from apps.api.app.services import paper_protection_monitor as monitor\n" + fixture,
            "isolate monitor unit tests from local user database",
        )
    updates["tests/test_paper_protection_monitor.py"] = protection_tests

    main_py = read("apps/api/app/main.py")
    if 'version="5.4.0"' not in main_py and 'version="5.7.0"' not in main_py:
        raise RuntimeError("Could not locate expected API version 5.4.0")
    updates["apps/api/app/main.py"] = main_py.replace('version="5.4.0"', 'version="5.7.0"').replace(
        '"release": "5.4.0"', '"release": "5.7.0"'
    )

    readme = read("README.md")
    marker = "<!-- NEXORA_BUILDS_5_5_TO_5_7 -->"
    if marker not in readme:
        updates["README.md"] = readme.rstrip() + "\n\n" + marker + "\n\n## Builds 5.5.0–5.7.0 — unified Live-Paper risk\n\nSee `docs/BUILDS_5.5_TO_5.7_PORTFOLIO_RISK.md` and `docs/DEVELOPMENT_WORKFLOW.md`.\n"

    updates["PAPER_ENGINE_VERSION"] = ""  # virtual marker; updated inside unified_paper.py
    updates.pop("PAPER_ENGINE_VERSION")

    # Catch syntax errors in every Python source file that will be installed before writing any changes.
    python_paths = [
        "apps/api/app/services/unified_paper_risk.py",
        "tests/test_unified_paper_risk.py",
        "tests/test_unified_realized_risk.py",
        "tests/test_unified_protection_monitor.py",
        "scripts/apply-build-5.5-to-5.7.py",
    ]
    for path in python_paths:
        source = (ROOT / path).read_text(encoding="utf-8")
        compile(source, path, "exec")
    for path, source in updates.items():
        compile(source, path, "exec") if path.endswith(".py") else None

    # Write modified source atomically. The manifest is updated only after all source writes succeed.
    for path, source in updates.items():
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".nexora-tmp")
        temporary.write_text(source, encoding="utf-8", newline="")
        temporary.replace(target)

    manifest_path = ROOT / "BUILD_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["release"] = RELEASE
    manifest["baseline_branch"] = "main"
    manifest["baseline_commit"] = BASELINE
    files = manifest.setdefault("files", {})
    tracked_paths = [
        "apps/api/app/services/paper_currency_exposure.py",
        "apps/api/app/services/unified_paper_risk.py",
        "apps/api/app/services/portfolio_risk.py",
        "apps/api/app/services/paper_circuit_breakers.py",
        "apps/api/app/services/unified_paper.py",
        "apps/api/app/services/paper_protection_monitor.py",
        "apps/api/app/main.py",
        "tests/test_unified_paper_risk.py",
        "tests/test_unified_realized_risk.py",
        "tests/test_unified_protection_monitor.py",
        "tests/test_paper_protection_monitor.py",
        "docs/DEVELOPMENT_WORKFLOW.md",
        "docs/BUILDS_5.5_TO_5.7_PORTFOLIO_RISK.md",
        "README-BUILDS-5.5-5.7.txt",
        "scripts/apply-build-5.5-to-5.7.py",
        "README.md",
    ]
    for path in tracked_paths:
        files[path] = git_blob_sha(ROOT / path)
    manifest["validation"] = {
        "overlay_python_syntax": "Passed by apply script before source writes",
        "focused_tests": "Must be run locally after applying the overlay",
        "full_existing_project_suite": "Must be run locally with scripts/run-tests.ps1 before approval",
        "dashboard_production_build": "Included in scripts/run-tests.ps1; must pass locally before approval",
        "local_runtime_test": "Not run by the packaging environment",
    }
    manifest["safety"] = {
        "historical_downloads": 0,
        "provider_network_requests_during_apply": 0,
        "archive_writes_during_apply": 0,
        "paper_orders_created_during_apply": 0,
        "broker_orders_sent": 0,
        "live_trading_enabled": False,
    }
    manifest["excluded"] = [
        ".data/", ".env", ".venv/", "node_modules/", "SQLite databases",
        "AWS/FRED/broker credentials", "downloaded market data",
    ]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print("Applied Nexora Builds 5.5.0–5.7.0 source update.")
    print("Updated: unified Live-Paper exposure, realized risk events, and protection monitoring.")
    print("Updated API and paper-engine version to 5.7.0.")
    print("Updated BUILD_MANIFEST.json with Git blob hashes.")
    print("No market data was downloaded, no archives were modified, and no orders were created.")
    print("Next: run focused tests and scripts\\run-tests.ps1; do not commit/push until owner approval.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Build 5.5–5.7 apply aborted before manifest completion: {exc}", file=sys.stderr)
        raise SystemExit(1)
