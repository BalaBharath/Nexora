from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_BASELINE = "5ab46dc1eecf888dd7d31cead1b53421d99b4f42"
MARKER = "NEXORA_BUILD_5_8_ORDER_LIFECYCLE"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def write(path: str, content: str) -> None:
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one patch anchor for {label}; found {count}.")
    return source.replace(old, new, 1)


def git_blob_sha(path: str) -> str:
    result = subprocess.run(
        ["git", "hash-object", "--", path], cwd=ROOT,
        check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def patch_unified_paper() -> None:
    path = "apps/api/app/services/unified_paper.py"
    src = read(path)
    if MARKER in src:
        raise RuntimeError("Build 5.8 marker already exists; refusing to apply twice.")
    if 'PAPER_ENGINE_VERSION = "5.7.0"' not in src:
        raise RuntimeError("Expected paper engine version 5.7.0. Update from the agreed main baseline first.")

    src = replace_once(
        src,
        'PAPER_ENGINE_VERSION = "5.7.0"',
        f'PAPER_ENGINE_VERSION = "5.8.0"\n# {MARKER}',
        "paper engine version",
    )

    old_submit = '''    preferred_source = _live_source() if mode == "LIVE_PAPER" else None

    with db_session() as conn:
        previous = conn.execute(
            "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if previous:
            if previous["request_sha256"] != request_hash:
                raise ValueError("Idempotency key was already used with different order parameters.")
            return {"order": dict(previous), "replayed": True, "simulated_only": True,
                    "live_trading_enabled": False}'''
    new_submit = '''    # Check idempotency before touching the market-data adapter. This lets a
    # retry replay its persisted result even after a source disconnects.
    with db_session() as preflight_conn:
        previous = preflight_conn.execute(
            "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if previous:
            if previous["request_sha256"] != request_hash:
                raise ValueError("Idempotency key was already used with different order parameters.")
            return {"order": dict(previous), "replayed": True, "simulated_only": True,
                    "live_trading_enabled": False}

    # Resolve the terminal/source lock before acquiring the SQLite write lock.
    preferred_source = _live_source() if mode == "LIVE_PAPER" else None

    with db_session() as conn:
        # Serialize idempotency, exposure checks, reservation and order insertion.
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute(
            "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if previous:
            if previous["request_sha256"] != request_hash:
                raise ValueError("Idempotency key was already used with different order parameters.")
            return {"order": dict(previous), "replayed": True, "simulated_only": True,
                    "live_trading_enabled": False}'''
    src = replace_once(src, old_submit, new_submit, "order idempotency preflight before market-data source")

    exit_reservation = '''        if status == "ACCEPTED" and purpose == "EXIT":
            reserved_row = conn.execute(
                """SELECT COALESCE(SUM(requested_quantity-filled_quantity),0) AS quantity
                   FROM paper_engine_orders
                   WHERE position_id=? AND mode=? AND purpose='EXIT'
                     AND status IN ('SUBMITTED','ACCEPTED','PARTIALLY_FILLED')""",
                (position_id, mode),
            ).fetchone()
            reserved = max(0.0, float(reserved_row["quantity"] or 0))
            open_row = conn.execute(
                "SELECT open_quantity_units FROM paper_engine_positions WHERE position_id=? AND mode=?",
                (position_id, mode),
            ).fetchone()
            available = max(0.0, float(open_row["open_quantity_units"] or 0) - reserved) if open_row else 0.0
            if quantity > available + 1e-9:
                reason = (f"Exit quantity exceeds unreserved open quantity ({available:g} available; "
                          f"{reserved:g} already reserved).")
                if mode == "LIVE_PAPER":
                    status, rejection = "REJECTED", reason
                else:
                    raise ValueError(reason)

        order_id = str(uuid4())'''
    src = replace_once(src, '        order_id = str(uuid4())', exit_reservation, "exit quantity reservation")

    helper = '''def _fill_request_fingerprint(order: dict, quantity_units: float, quote: dict | None):
    quantity = _number(quantity_units, "quantity_units", 1e-8, 1_000_000_000)
    request = {"order_id": str(order["order_id"]), "mode": str(order["mode"]),
               "quantity_units": quantity}
    normalized_quote = None
    if order["mode"] == "HISTORICAL_PAPER":
        normalized_quote = _historical_quote(quote, order=order)
        request["quote"] = normalized_quote
    elif quote is not None:
        raise ValueError("Live-Paper quotes are read from the connected market-data adapter, not caller input.")
    digest = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return quantity, digest, normalized_quote


def _fill_replay_result(conn, prior_fill, request_sha256: str, quantity: float,
                        normalized_quote: dict | None) -> dict:
    fill = dict(prior_fill)
    if fill["order_id"] == "":
        raise ValueError("Fill idempotency key does not identify a valid order.")
    try:
        payload = json.loads(fill["payload_json"] or "{}")
    except (TypeError, ValueError):
        payload = {}
    stored_hash = payload.get("request_sha256")
    if stored_hash:
        if stored_hash != request_sha256:
            raise ValueError("Fill idempotency key was already used with different request parameters.")
    else:
        # Backward-compatible verification for fills written before Build 5.8.
        if abs(float(fill["quantity_units"]) - quantity) > 1e-9:
            raise ValueError("Fill idempotency key was already used with different request parameters.")
        if normalized_quote is not None:
            legacy_pairs = {
                "bid": (float(fill["reference_bid"]), float(normalized_quote["bid"])),
                "ask": (float(fill["reference_ask"]), float(normalized_quote["ask"])),
            }
            if any(abs(left-right) > 1e-12 for left, right in legacy_pairs.values()):
                raise ValueError("Fill idempotency key was already used with a different historical quote.")
            for old_key, new_key in (("quote_event_time", "event_time"),
                                     ("quote_available_at", "available_at"),
                                     ("provider_id", "provider_id"),
                                     ("broker_label", "broker_label"),
                                     ("source_name", "source_name"),
                                     ("quote_id", "quote_id")):
                if str(payload.get(old_key) or "") != str(normalized_quote.get(new_key) or ""):
                    raise ValueError("Fill idempotency key was already used with a different historical quote.")

    order_row = conn.execute(
        "SELECT * FROM paper_engine_orders WHERE order_id=?", (fill["order_id"],)
    ).fetchone()
    position_row = conn.execute(
        "SELECT * FROM paper_engine_positions WHERE position_id=?", (fill["position_id"],)
    ).fetchone()
    return {
        "order": dict(order_row) if order_row else None,
        "fill": fill,
        "position": dict(position_row) if position_row else None,
        "replayed": True,
        "simulated_only": True,
        "live_trading_enabled": False,
    }


'''
    src = replace_once(src, 'def fill_paper_order(\n', helper + 'def fill_paper_order(\n', "fill idempotency helpers")

    old_prefetch = '''    with db_session() as read_conn:
        current = read_conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()
        if not current:
            raise ValueError("Paper order not found.")
        mode, symbol = current["mode"], current["symbol"]
        expected_provider, expected_broker = current["provider_id"], current["broker_label"]'''
    new_prefetch = '''    with db_session() as read_conn:
        current = read_conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()
        if not current:
            raise ValueError("Paper order not found.")
        current_order = dict(current)
        mode, symbol = current_order["mode"], current_order["symbol"]
        expected_provider, expected_broker = current_order["provider_id"], current_order["broker_label"]
        normalized_quantity, request_sha256, normalized_quote = _fill_request_fingerprint(
            current_order, quantity_units, quote
        )
        prior = read_conn.execute(
            "SELECT * FROM paper_engine_fills WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if prior:
            if prior["order_id"] != order_id:
                raise ValueError("Fill idempotency key was already used for another order.")
            return _fill_replay_result(
                read_conn, prior, request_sha256, normalized_quantity, normalized_quote
            )'''
    src = replace_once(src, old_prefetch, new_prefetch, "fill idempotency preflight")

    src = replace_once(
        src,
        '    with db_session() as conn:\n        prior_fill = conn.execute(\n            "SELECT * FROM paper_engine_fills WHERE idempotency_key=?", (idempotency_key,)\n        ).fetchone()\n        if prior_fill:\n            if prior_fill["order_id"] != order_id:\n                raise ValueError("Fill idempotency key was already used for another order.")\n            return {"fill":dict(prior_fill),"replayed":True,"simulated_only":True,\n                    "live_trading_enabled":False}',
        '    with db_session() as conn:\n        # Prevent competing fills/cancellation from reading the same remaining quantity.\n        conn.execute("BEGIN IMMEDIATE")\n        prior_fill = conn.execute(\n            "SELECT * FROM paper_engine_fills WHERE idempotency_key=?", (idempotency_key,)\n        ).fetchone()\n        if prior_fill:\n            if prior_fill["order_id"] != order_id:\n                raise ValueError("Fill idempotency key was already used for another order.")\n            return _fill_replay_result(\n                conn, prior_fill, request_sha256, normalized_quantity, normalized_quote\n            )',
        "serialized fill and replay handling",
    )

    src = replace_once(
        src,
        '            "quote_id":live_quote["quote_id"],"quote_age_seconds":live_quote.get("quote_age_seconds"),\n        }',
        '            "quote_id":live_quote["quote_id"],"quote_age_seconds":live_quote.get("quote_age_seconds"),\n            "request_sha256":request_sha256,\n        }',
        "persist fill request fingerprint",
    )

    src = replace_once(
        src,
        '    with db_session() as conn:\n        row = conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()\n        if not row:',
        '    with db_session() as conn:\n        conn.execute("BEGIN IMMEDIATE")\n        row = conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()\n        if not row:',
        "serialized cancellation",
    )
    src = replace_once(
        src,
        '        if row["status"] not in {"SUBMITTED","ACCEPTED","PARTIALLY_FILLED"}:\n            raise ValueError(f"Order cannot be cancelled from status {row[\'status\']}.")',
        '        if row["status"] == "CANCELLED":\n            return {"order":dict(row),"replayed":True,"simulated_only":True,"live_trading_enabled":False}\n        if row["status"] not in {"SUBMITTED","ACCEPTED","PARTIALLY_FILLED"}:\n            raise ValueError(f"Order cannot be cancelled from status {row[\'status\']}.")',
        "idempotent cancellation replay",
    )
    src = replace_once(
        src,
        """        return {"order":dict(conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()),
                "simulated_only":True,"live_trading_enabled":False}""",
        """        return {"order":dict(conn.execute("SELECT * FROM paper_engine_orders WHERE order_id=?",(order_id,)).fetchone()),
                "replayed":False,"simulated_only":True,"live_trading_enabled":False}""",
        "cancellation response replay flag",
    )

    src = replace_once(
        src,
        '    with db_session() as conn:\n        row=conn.execute("SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)).fetchone()',
        '    with db_session() as conn:\n        conn.execute("BEGIN IMMEDIATE")\n        row=conn.execute("SELECT * FROM paper_engine_positions WHERE position_id=?",(position_id,)).fetchone()',
        "serialized protection update",
    )

    close_start = src.index("def close_paper_position(")
    state_start = src.index("def paper_engine_state(", close_start)
    new_close = '''def _derived_close_keys(idempotency_key: str) -> tuple[str, str]:
    raw = str(idempotency_key or "")
    if not 8 <= len(raw) <= 128:
        raise ValueError("idempotency_key must contain 8 to 128 characters")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"close:{digest}:order", f"close:{digest}:fill"


def close_paper_position(*, position_id: str, quantity_units: float | None = None,
                         idempotency_key: str, quote: dict | None = None,
                         slippage_bps_per_side: float = 0.5,
                         commission_bps_per_side: float = 2.0,
                         decision_time: str | None = None) -> dict:
    _ensure_schema()
    order_key, fill_key = _derived_close_keys(idempotency_key)
    # Retain compatibility with close commands written by 5.7 and earlier,
    # whose derived keys used a truncated caller token.
    legacy_order_key = str(idempotency_key)[:110] + ":order"
    legacy_fill_key = str(idempotency_key)[:110] + ":fill"
    active_fill_key = fill_key
    with db_session() as conn:
        existing_row = conn.execute(
            "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (order_key,)
        ).fetchone()
        if not existing_row and legacy_order_key != order_key:
            legacy_row = conn.execute(
                "SELECT * FROM paper_engine_orders WHERE idempotency_key=?", (legacy_order_key,)
            ).fetchone()
            # A pre-5.8 truncated key may belong to a different request that
            # shared its first 110 characters. Only adopt it for the same position.
            if legacy_row and legacy_row["position_id"] == position_id and legacy_row["purpose"] == "EXIT":
                existing_row = legacy_row
                order_key = legacy_order_key
                active_fill_key = legacy_fill_key
        existing_fill = conn.execute(
            "SELECT * FROM paper_engine_fills WHERE idempotency_key=?", (active_fill_key,)
        ).fetchone()
        position_row = conn.execute(
            "SELECT * FROM paper_engine_positions WHERE position_id=?", (position_id,)
        ).fetchone()

    if existing_row:
        existing_order = dict(existing_row)
        if existing_order["position_id"] != position_id or existing_order["purpose"] != "EXIT":
            raise ValueError("Close idempotency key belongs to a different position or order purpose.")
        requested = float(existing_order["requested_quantity"])
        if quantity_units is not None:
            supplied = _number(quantity_units, "quantity_units", 1e-8, 1_000_000_000)
            if abs(supplied-requested) > 1e-9:
                raise ValueError("Close idempotency key was already used with a different quantity.")
        commission = _number(commission_bps_per_side, "commission_bps_per_side", 0, 1000)
        slippage = _number(slippage_bps_per_side, "slippage_bps_per_side", 0, 1000)
        if abs(float(existing_order["commission_bps_per_side"])-commission) > 1e-12:
            raise ValueError("Close idempotency key was already used with different commission assumptions.")
        if abs(float(existing_order["slippage_bps_per_side"])-slippage) > 1e-12:
            raise ValueError("Close idempotency key was already used with different slippage assumptions.")
        if decision_time is not None and _iso(_utc(decision_time, "decision_time")) != existing_order["decision_time"]:
            raise ValueError("Close idempotency key was already used with a different decision time.")
        if existing_fill:
            replay_quantity = float(existing_fill["quantity_units"])
            return fill_paper_order(
                order_id=existing_order["order_id"], quantity_units=replay_quantity,
                idempotency_key=active_fill_key, quote=quote,
            )
        if existing_order["status"] not in {"ACCEPTED", "PARTIALLY_FILLED"}:
            raise ValueError(f"Close order cannot be resumed from status {existing_order['status']}.")
        remaining = requested-float(existing_order["filled_quantity"])
        if remaining <= 1e-9:
            raise ValueError("Close order has no remaining quantity to fill.")
        return fill_paper_order(
            order_id=existing_order["order_id"], quantity_units=remaining,
            idempotency_key=active_fill_key, quote=quote,
        )

    if not position_row or position_row["status"] == "CLOSED":
        raise ValueError("Open paper position not found.")
    pos = dict(position_row)
    quantity = float(pos["open_quantity_units"]) if quantity_units is None else _number(
        quantity_units, "quantity_units", 1e-8, float(pos["open_quantity_units"])
    )
    side = "SHORT" if pos["side"] == "LONG" else "LONG"
    order = submit_paper_order(
        mode=pos["mode"], symbol=pos["symbol"], side=side, quantity_units=quantity,
        idempotency_key=order_key,
        decision_time=decision_time or (quote or {}).get("event_time") or utc_now(),
        strategy_id=pos["strategy_id"], purpose="EXIT", position_id=position_id,
        commission_bps_per_side=commission_bps_per_side,
        slippage_bps_per_side=slippage_bps_per_side,
        source_name=pos["source_name"], portfolio_key=pos["portfolio_key"],
    )
    if order["order"]["status"] == "REJECTED":
        raise ValueError(order.get("rejection_reason") or "Close order rejected.")
    return fill_paper_order(
        order_id=order["order"]["order_id"], quantity_units=quantity,
        idempotency_key=fill_key, quote=quote,
    )


'''
    src = src[:close_start] + new_close + src[state_start:]
    write(path, src)


def patch_versions_and_docs() -> None:
    path = "apps/api/app/main.py"
    src = read(path)
    src = replace_once(src, 'version="5.7.0"', 'version="5.8.0"', "API version")
    src = replace_once(src, '"release": "5.7.0"', '"release": "5.8.0"', "root release value")
    write(path, src)

    readme = read("README.md")
    note = "\n\n## Nexora Build 5.8.0\n\nOrder-lifecycle reliability: serialized paper-order state transitions, strict fill idempotency, reserved exit quantities, safe cancel retries, and replayable close requests. Live broker execution remains disabled.\n"
    if "## Nexora Build 5.8.0" not in readme:
        write("README.md", readme.rstrip() + note)


def update_manifest() -> None:
    path = ROOT / "BUILD_MANIFEST.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["release"] = "Nexora Build 5.8.0 Order Lifecycle Reliability"
    manifest["baseline_branch"] = "main"
    manifest["baseline_commit"] = EXPECTED_BASELINE
    files = manifest.setdefault("files", {})
    tracked = [
        "apps/api/app/services/unified_paper.py",
        "apps/api/app/main.py",
        "README.md",
        "tests/test_order_lifecycle_reliability.py",
        "docs/BUILDS_5.8_ORDER_LIFECYCLE.md",
        "README-BUILD-5.8.txt",
        "scripts/apply-build-5.8.py",
    ]
    for rel in tracked:
        full = ROOT / rel
        if not full.is_file():
            raise RuntimeError(f"Manifest target is missing: {rel}")
        files[rel] = git_blob_sha(rel)
    manifest["validation"] = {
        "patch_python_syntax": "Passed before applying source changes",
        "focused_tests": "Must pass locally before approval",
        "full_existing_project_suite": "Must pass scripts/run-tests.ps1 before approval",
        "dashboard_production_build": "Must pass locally before approval",
        "runtime_and_concurrency_stress": "Must be reviewed and run locally before approval",
    }
    manifest["safety"] = {
        "historical_downloads": 0,
        "provider_network_requests_during_apply": 0,
        "archive_writes_during_apply": 0,
        "paper_orders_created_during_apply": 0,
        "broker_orders_sent": 0,
        "live_trading_enabled": False,
    }
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    if not (ROOT / ".git").exists():
        raise RuntimeError("Run this script from an extracted Nexora Git working tree.")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
        capture_output=True, text=True,
    ).stdout.strip()
    if head != EXPECTED_BASELINE:
        raise RuntimeError(
            f"Unexpected HEAD {head}. Build 5.8 was prepared for {EXPECTED_BASELINE}; "
            "fetch the latest agreed main before applying."
        )
    if subprocess.run(["git", "branch", "--show-current"], cwd=ROOT,
                      check=True, capture_output=True, text=True).stdout.strip() != "main":
        raise RuntimeError("Build 5.8 must be applied on the agreed main branch.")
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT,
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    allowed_overlay = {
        "?? README-BUILD-5.8.txt",
        "?? docs/BUILDS_5.8_ORDER_LIFECYCLE.md",
        "?? scripts/apply-build-5.8.py",
        "?? tests/test_order_lifecycle_reliability.py",
    }
    unexpected = [line for line in status if line not in allowed_overlay]
    if unexpected:
        raise RuntimeError(
            "Working tree contains changes outside the Build 5.8 overlay. "
            "Review/stash them before applying: " + "; ".join(unexpected)
        )

    # Validate package-owned Python sources before modifying the project.
    import py_compile
    py_compile.compile(str(ROOT / "scripts" / "apply-build-5.8.py"), doraise=True)
    test_file = ROOT / "tests" / "test_order_lifecycle_reliability.py"
    if not test_file.exists():
        raise RuntimeError("Extract the complete Build 5.8 overlay into the project root before applying.")
    py_compile.compile(str(test_file), doraise=True)

    patch_unified_paper()
    patch_versions_and_docs()
    update_manifest()
    print("Applied Nexora Build 5.8.0 source update.")
    print("Updated: serialized order/fill/cancel/protection transitions, idempotent fill replay, exit reservations, and close retries.")
    print("Updated API and paper-engine version to 5.8.0.")
    print("No market data was downloaded, no archives were modified, and no orders were created.")
    print("Next: run focused tests and scripts\\run-tests.ps1; do not commit/push until owner approval.")


if __name__ == "__main__":
    main()
