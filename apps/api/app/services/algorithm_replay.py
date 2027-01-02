"""Point-in-time algorithm replay using existing complete local bid/ask tick bars."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from uuid import uuid4

from ..core.database import db_session
from .point_in_time import list_facts_as_of, POLICIES
from .tick_bars import MAX_RESEARCH_RANGE_DAYS, read_tick_bars
from .unified_algorithm import evaluate_strategy
from .unified_paper import submit_paper_order, fill_paper_order, protect_paper_position

REPLAY_VERSION = "5.6.0"


def _iso_ms(value: int) -> str:
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).isoformat()


def _price(row: dict, key: str) -> float:
    try:
        value=float(row[key])
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        raise ValueError(f"Tick-derived bar is missing {key}") from exc
    if not value > 0:
        raise ValueError(f"Tick-derived bar contains invalid {key}")
    return value


def _persist_schema() -> None:
    with db_session() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS algorithm_replay_runs(
          run_id TEXT PRIMARY KEY,created_at TEXT NOT NULL,status TEXT NOT NULL,
          config_json TEXT NOT NULL,summary_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_algorithm_replay_runs_created
          ON algorithm_replay_runs(created_at DESC);
        CREATE TABLE IF NOT EXISTS algorithm_replay_decisions(
          decision_row_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,decision_time TEXT NOT NULL,
          symbol TEXT NOT NULL,strategy_id TEXT NOT NULL,direction TEXT NOT NULL,
          snapshot_sha256 TEXT NOT NULL,fact_ids_json TEXT NOT NULL,decision_json TEXT NOT NULL,
          FOREIGN KEY(run_id) REFERENCES algorithm_replay_runs(run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_algorithm_replay_decisions_run
          ON algorithm_replay_decisions(run_id,decision_time);
        CREATE TRIGGER IF NOT EXISTS algorithm_replay_decisions_no_update
          BEFORE UPDATE ON algorithm_replay_decisions BEGIN SELECT RAISE(ABORT,'algorithm replay decisions are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS algorithm_replay_decisions_no_delete
          BEFORE DELETE ON algorithm_replay_decisions BEGIN SELECT RAISE(ABORT,'algorithm replay decisions are append-only'); END;
        CREATE TABLE IF NOT EXISTS algorithm_replay_execution_journal(
          journal_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,decision_time TEXT NOT NULL,
          recorded_at TEXT NOT NULL,event_type TEXT NOT NULL,decision_id TEXT NOT NULL,
          symbol TEXT NOT NULL,strategy_id TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,
          order_id TEXT,fill_id TEXT,position_id TEXT,quote_time TEXT,fill_price REAL,
          payload_json TEXT NOT NULL,
          FOREIGN KEY(run_id) REFERENCES algorithm_replay_runs(run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_algorithm_replay_execution_journal_run
          ON algorithm_replay_execution_journal(run_id,decision_time,recorded_at);
        CREATE TRIGGER IF NOT EXISTS algorithm_replay_execution_journal_no_update
          BEFORE UPDATE ON algorithm_replay_execution_journal BEGIN SELECT RAISE(ABORT,'algorithm replay execution journal is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS algorithm_replay_execution_journal_no_delete
          BEFORE DELETE ON algorithm_replay_execution_journal BEGIN SELECT RAISE(ABORT,'algorithm replay execution journal is append-only'); END;
        """)


def _validate_quote_bar(row: dict) -> None:
    for key in ("bid_open","ask_open","bid_high","ask_high","bid_low","ask_low",
                "bid_close","ask_close","mid_open","mid_high","mid_low","mid_close"):
        _price(row,key)
    if _price(row,"ask_open") < _price(row,"bid_open"):
        raise ValueError("Tick-derived ask is below bid.")
    if _price(row,"ask_close") < _price(row,"bid_close"):
        raise ValueError("Tick-derived close ask is below bid.")


def _record_execution_journal(run_id: str, event: dict) -> dict:
    """Persist one run-linked paper execution/skip fact in an append-only table."""
    required = ("decision_time", "decision_id", "symbol", "strategy_id", "snapshot_sha256", "action")
    missing = [key for key in required if not event.get(key)]
    if missing:
        raise ValueError("Execution journal event is missing required lineage: " + ", ".join(missing))
    payload = dict(event)
    journal_id = str(uuid4())
    recorded_at = datetime.now(timezone.utc).isoformat()
    payload["journal_id"] = journal_id
    payload["recorded_at"] = recorded_at
    with db_session() as conn:
        conn.execute(
            """INSERT INTO algorithm_replay_execution_journal
               (journal_id,run_id,decision_time,recorded_at,event_type,decision_id,symbol,
                strategy_id,snapshot_sha256,order_id,fill_id,position_id,quote_time,fill_price,payload_json)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (journal_id, run_id, str(payload["decision_time"]), recorded_at,
             str(payload["action"]), str(payload["decision_id"]), str(payload["symbol"]),
             str(payload["strategy_id"]), str(payload["snapshot_sha256"]),
             payload.get("order_id"), payload.get("fill_id"), payload.get("position_id"),
             payload.get("quote_time"), payload.get("fill_price"),
             json.dumps(payload, sort_keys=True)),
        )
    return payload


def run_algorithm_replay(
    *, symbols: list[str], timeframe: str, start_date: date, end_date: date,
    provider_id: str = "dukascopy_s3", strategy_ids: list[str] | None = None,
    availability_policy: str = "SOURCE_TIMESTAMP_RECONSTRUCTION",
    source_delay_seconds: float = 0, commission_bps_per_side: float = 2,
    slippage_bps_per_side: float = 0.5, quantity_units: float = 10000,
    max_decisions: int = 2000,
) -> dict:
    from .unified_paper import _number

    normalized=[str(x).upper().replace("/","").strip() for x in symbols]
    if not normalized or len(normalized)>7 or len(set(normalized))!=len(normalized):
        raise ValueError("Select one to seven unique registered Forex pairs.")
    if not strategy_ids: strategy_ids=["ema_trend","rsi_reversion"]
    if not set(strategy_ids).issubset({"ema_trend","rsi_reversion"}) or len(set(strategy_ids))!=len(strategy_ids):
        raise ValueError("strategy_ids must be unique registered strategies.")
    if availability_policy not in POLICIES:
        raise ValueError(f"availability_policy must be one of {', '.join(POLICIES)}")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date.")
    if (end_date-start_date).days+1 > MAX_RESEARCH_RANGE_DAYS:
        raise ValueError(f"Algorithm replay is limited to {MAX_RESEARCH_RANGE_DAYS} calendar days per run.")
    if not str(provider_id).strip() or len(str(provider_id))>80:
        raise ValueError("provider_id must contain 1 to 80 characters.")
    delay=_number(source_delay_seconds,"source_delay_seconds",0,3600)
    commission=_number(commission_bps_per_side,"commission_bps_per_side",0,1000)
    slippage=_number(slippage_bps_per_side,"slippage_bps_per_side",0,1000)
    quantity=_number(quantity_units,"quantity_units",1e-8,1_000_000_000)
    max_decisions=int(max_decisions)
    if not 1<=max_decisions<=10000:
        raise ValueError("max_decisions must be between 1 and 10000.")

    # Read/validate every requested archive before creating any simulated order.
    archives={}
    expected_decisions=0
    for symbol in normalized:
        rows=read_tick_bars(symbol,timeframe,start_date,end_date,limit=10000,
                            provider_id=provider_id,require_complete=True)
        rows=sorted(rows,key=lambda x:int(x["bucket_start_ts_ms"]))
        if len(rows)<60:
            raise ValueError(f"{symbol} has only {len(rows)} complete local {timeframe} bid/ask bars; at least 60 are required.")
        for row in rows:
            _validate_quote_bar(row)
        archives[symbol]=rows
        expected_decisions += sum(max(0,len(rows)-(52 if strategy=="ema_trend" else 16))
                                  for strategy in strategy_ids)
    if expected_decisions>max_decisions:
        raise ValueError(f"Replay would produce up to {expected_decisions} decisions, exceeding max_decisions={max_decisions}. Narrow the date range or raise the limit.")

    _persist_schema()
    run_id=str(uuid4())
    created=datetime.now(timezone.utc).isoformat()
    # All selected symbols and strategies share one isolated Historical-Paper book.
    portfolio_key=f"historical-replay:{run_id}"
    config_data={
        "symbols":normalized,"timeframe":timeframe,"start_date":start_date.isoformat(),
        "end_date":end_date.isoformat(),"provider_id":provider_id,"strategy_ids":strategy_ids,
        "availability_policy":availability_policy,"source_delay_seconds":delay,
        "commission_bps_per_side":commission,"slippage_bps_per_side":slippage,
        "quantity_units":quantity,"engine_version":"5.2.0","replay_version":REPLAY_VERSION,
        "portfolio_key":portfolio_key,
        "portfolio_scope":"ONE_RUN_WIDE_BOOK_SHARED_BY_ALL_SELECTED_SYMBOLS_AND_STRATEGIES",
        "paper_engine_version":"5.4.0",
        "source":"existing complete local provider-scoped bid/ask tick-bar archive",
    }
    with db_session() as conn:
        conn.execute("INSERT INTO algorithm_replay_runs(run_id,created_at,status,config_json,summary_json) VALUES(?,?,?,?,?)",
                     (run_id,created,"RUNNING",json.dumps(config_data,sort_keys=True),"{}"))

    decisions=[]; executions=[]; skipped=[]; open_positions=[]; execution_journal=[]
    try:
        for symbol,rows in archives.items():
            for strategy_id in strategy_ids:
                position=None
                minimum=52 if strategy_id=="ema_trend" else 16
                for execution_index in range(minimum,len(rows)):
                    prior=rows[:execution_index]
                    signal_bar=prior[-1]
                    decision_time_ms=int(signal_bar["bucket_end_ts_ms"])+int(delay*1000)
                    decision_time=_iso_ms(decision_time_ms)
                    execution_bar=rows[execution_index]
                    facts=list_facts_as_of(decision_time,availability_policy,limit=500)
                    fact_ids=sorted(str(f["fact_id"]) for f in facts)

                    strategy_bars=[]
                    for row in prior:
                        close_ms=int(row["bucket_end_ts_ms"])
                        available_ms=close_ms+int(delay*1000)
                        strategy_bars.append({
                            "bar_id":f"{provider_id}:{symbol}:{timeframe}:{row['bucket_start_ts_ms']}",
                            "timestamp":_iso_ms(close_ms),"available_at":_iso_ms(available_ms),
                            "open":_price(row,"mid_open"),"high":_price(row,"mid_high"),
                            "low":_price(row,"mid_low"),"close":_price(row,"mid_close"),
                            "quality":"VALID","source":provider_id,
                        })
                    spread_mid=(_price(signal_bar,"ask_close")+_price(signal_bar,"bid_close"))/2
                    spread_bps=max(0,(_price(signal_bar,"ask_close")-_price(signal_bar,"bid_close")) /
                                   max(1e-12,spread_mid)*10000)
                    decision=evaluate_strategy(
                        strategy_id=strategy_id,symbol=symbol,timeframe=timeframe,
                        bars=strategy_bars,decision_time=decision_time,
                        cost_model={"spread_bps":spread_bps,"commission_bps_per_side":commission,
                                    "slippage_bps_per_side":slippage},
                    )
                    snapshot_material={
                        "provider_id":provider_id,"symbol":symbol,"timeframe":timeframe,
                        "decision_time":decision_time,
                        "bar_ids":[bar["bar_id"] for bar in strategy_bars],
                        "fact_ids":fact_ids,"availability_policy":availability_policy,
                    }
                    snapshot_hash=hashlib.sha256(json.dumps(snapshot_material,sort_keys=True,separators=(",",":")).encode()).hexdigest()
                    decision.update({"replay_run_id":run_id,"snapshot_sha256":snapshot_hash,
                                     "fact_ids":fact_ids,"availability_policy":availability_policy,
                                     "news_macro_context":"Point-in-time fact IDs captured; baseline strategy rules do not consume news as an unverified signal."})
                    with db_session() as conn:
                        conn.execute(
                            """INSERT INTO algorithm_replay_decisions
                            (decision_row_id,run_id,decision_time,symbol,strategy_id,direction,
                             snapshot_sha256,fact_ids_json,decision_json) VALUES(?,?,?,?,?,?,?,?,?)""",
                            (str(uuid4()),run_id,decision_time,symbol,strategy_id,decision["decision"],
                             snapshot_hash,json.dumps(fact_ids),json.dumps(decision,sort_keys=True)),
                        )
                    decisions.append({"symbol":symbol,"strategy_id":strategy_id,"decision":decision["decision"],
                                      "decision_time":decision_time,"decision_id":decision["decision_id"],
                                      "snapshot_sha256":snapshot_hash})

                    # The archive is bar-aggregated, not a per-tick query service.
                    # Use the next complete bar's final recorded quote only when its
                    # tick timestamp is after the decision cutoff. This is delayed but
                    # avoids pretending the bar's opening quote was still available.
                    quote_event_ms=int(execution_bar.get("last_event_ts_ms") or 0)
                    if quote_event_ms<=0:
                        skipped_record={"action":"SKIPPED","symbol":symbol,"strategy_id":strategy_id,
                                        "decision_time":decision_time,"decision_id":decision["decision_id"],
                                        "snapshot_sha256":snapshot_hash,
                                        "reason":"NEXT_BAR_HAS_NO_RECORDED_QUOTE_TIMESTAMP"}
                        skipped.append(skipped_record)
                        execution_journal.append(_record_execution_journal(run_id,skipped_record))
                        continue
                    quote_time=_iso_ms(quote_event_ms)
                    if quote_event_ms<decision_time_ms:
                        skipped_record={"action":"SKIPPED","symbol":symbol,"strategy_id":strategy_id,
                                        "decision_time":decision_time,"decision_id":decision["decision_id"],
                                        "snapshot_sha256":snapshot_hash,
                                        "reason":"NEXT_QUOTE_PRECEDES_DATA_AVAILABILITY"}
                        skipped.append(skipped_record)
                        execution_journal.append(_record_execution_journal(run_id,skipped_record))
                        continue
                    open_quote={
                        "bid":_price(execution_bar,"bid_close"),"ask":_price(execution_bar,"ask_close"),
                        "event_time":quote_time,"available_at":quote_time,"provider_id":provider_id,
                        "source_name":provider_id,"quote_id":f"{provider_id}:{symbol}:{execution_bar['bucket_start_ts_ms']}:last",
                    }

                    if position:
                        side=position["side"]
                        stop=position["stop_loss_price"]; target=position["take_profit_price"]
                        trigger=None; trigger_reason=None
                        if side=="LONG":
                            bid_low=_price(execution_bar,"bid_low"); bid_high=_price(execution_bar,"bid_high")
                            if stop is not None and bid_low<=float(stop): trigger,trigger_reason=float(stop),"STOP_LOSS"
                            elif target is not None and bid_high>=float(target): trigger,trigger_reason=float(target),"TAKE_PROFIT"
                        else:
                            ask_high=_price(execution_bar,"ask_high"); ask_low=_price(execution_bar,"ask_low")
                            if stop is not None and ask_high>=float(stop): trigger,trigger_reason=float(stop),"STOP_LOSS"
                            elif target is not None and ask_low<=float(target): trigger,trigger_reason=float(target),"TAKE_PROFIT"
                        opposite=(decision["decision"]=="SHORT" if side=="LONG" else decision["decision"]=="LONG")
                        if trigger is not None or opposite:
                            close_quote=dict(open_quote)
                            reason=trigger_reason or "OPPOSITE_SIGNAL"
                            if trigger is not None:
                                # OHLC indicates the protective level was touched but
                                # cannot identify the exact trigger tick. Preserve the
                                # actual last recorded bid/ask and disclose this bar-level
                                # stop-first assumption instead of inventing a zero-spread quote.
                                close_quote["quote_id"] += ":"+reason
                                close_quote["trigger_model"]="BAR_TOUCH_EXIT_AT_LAST_RECORDED_BID_ASK_STOP_FIRST"
                            exit_side="SHORT" if side=="LONG" else "LONG"
                            exit_order=submit_paper_order(
                                mode="HISTORICAL_PAPER",symbol=symbol,side=exit_side,
                                quantity_units=float(position["open_quantity_units"]),
                                idempotency_key=f"{run_id}:{symbol}:{strategy_id}:{execution_index}:exit",
                                decision_time=decision_time,strategy_id=strategy_id,purpose="EXIT",
                                position_id=position["position_id"],commission_bps_per_side=commission,
                                slippage_bps_per_side=slippage,source_name=provider_id,
                                portfolio_key=portfolio_key,
                            )
                            fill=fill_paper_order(
                                order_id=exit_order["order"]["order_id"],
                                quantity_units=float(position["open_quantity_units"]),
                                idempotency_key=f"{run_id}:{symbol}:{strategy_id}:{execution_index}:exit-fill",
                                quote=close_quote,
                            )
                            execution_record={"symbol":symbol,"strategy_id":strategy_id,"action":"EXIT",
                                              "decision_time":decision_time,"decision_id":decision["decision_id"],
                                              "snapshot_sha256":snapshot_hash,"reason":reason,
                                              "order_id":fill["order"]["order_id"],
                                              "fill_id":fill["fill"]["fill_id"],"position_id":position["position_id"],
                                              "quote_time":quote_time,"fill_price":fill["fill"]["fill_price"],
                                              "fill_model":"BAR_TOUCH_EXIT_AT_LAST_RECORDED_BID_ASK_STOP_FIRST" if trigger is not None else "NEXT_BAR_LAST_RECORDED_BID_ASK"}
                            executions.append(execution_record)
                            execution_journal.append(_record_execution_journal(run_id,execution_record))
                            position=None
                            # Do not re-enter in the same bar that closed a position.
                            continue

                    if position is None and decision["decision"] in {"LONG","SHORT"}:
                        side=decision["decision"]
                        order=submit_paper_order(
                            mode="HISTORICAL_PAPER",symbol=symbol,side=side,quantity_units=quantity,
                            idempotency_key=f"{run_id}:{symbol}:{strategy_id}:{execution_index}:entry",
                            decision_time=decision_time,strategy_id=strategy_id,
                            decision_id=decision["decision_id"],commission_bps_per_side=commission,
                            slippage_bps_per_side=slippage,source_name=provider_id,
                            portfolio_key=portfolio_key,
                        )
                        if order["order"]["status"]!="ACCEPTED":
                            skipped_record={"action":"SKIPPED","symbol":symbol,"strategy_id":strategy_id,
                                            "decision_time":decision_time,"decision_id":decision["decision_id"],
                                            "snapshot_sha256":snapshot_hash,
                                            "order_id":order["order"]["order_id"],
                                            "reason":order.get("rejection_reason") or "ORDER_REJECTED"}
                            skipped.append(skipped_record)
                            execution_journal.append(_record_execution_journal(run_id,skipped_record))
                            continue
                        fill=fill_paper_order(
                            order_id=order["order"]["order_id"],quantity_units=quantity,
                            idempotency_key=f"{run_id}:{symbol}:{strategy_id}:{execution_index}:entry-fill",
                            quote=open_quote,
                        )
                        average=float(fill["position"]["average_entry_price"])
                        ref=float(decision["reference_price"])
                        stop_fraction=abs(ref-float(decision["stop_loss_price"]))/ref
                        target_fraction=abs(float(decision["take_profit_price"])-ref)/ref
                        stop=average*(1-stop_fraction if side=="LONG" else 1+stop_fraction)
                        target=average*(1+target_fraction if side=="LONG" else 1-target_fraction)
                        protect_paper_position(position_id=fill["position"]["position_id"],
                                               stop_loss_price=stop,take_profit_price=target)
                        position={**fill["position"],"stop_loss_price":stop,"take_profit_price":target}
                        execution_record={"symbol":symbol,"strategy_id":strategy_id,"action":"ENTRY",
                                          "decision_time":decision_time,"decision_id":decision["decision_id"],
                                          "snapshot_sha256":snapshot_hash,
                                          "order_id":fill["order"]["order_id"],"fill_id":fill["fill"]["fill_id"],
                                          "position_id":fill["position"]["position_id"],
                                          "fill_price":fill["fill"]["fill_price"],"quote_time":quote_time,
                                          "fill_model":"NEXT_BAR_LAST_RECORDED_BID_ASK"}
                        executions.append(execution_record)
                        execution_journal.append(_record_execution_journal(run_id,execution_record))

                if position:
                    open_positions.append({"symbol":symbol,"strategy_id":strategy_id,
                                            "position_id":position["position_id"],
                                            "portfolio_key":portfolio_key,
                                            "open_quantity_units":position["open_quantity_units"],
                                            "reason":"NO_LATER_QUOTE_AVAILABLE_TO_CLOSE_AT_REPLAY_BOUNDARY"})

        summary={
            "run_id":run_id,"status":"COMPLETED","symbols":normalized,"timeframe":timeframe,
            "decisions":len(decisions),"long_decisions":sum(x["decision"]=="LONG" for x in decisions),
            "short_decisions":sum(x["decision"]=="SHORT" for x in decisions),
            "wait_decisions":sum(x["decision"]=="WAIT" for x in decisions),
            "simulated_executions":len(executions),"skipped_executions":len(skipped),
            "open_positions_at_end":len(open_positions),
            "availability_policy_for_facts":availability_policy,"source_delay_seconds":delay,
            "commission_bps_per_side":commission,"slippage_bps_per_side":slippage,
            "source_provider_id":provider_id,
            "portfolio_key":portfolio_key,
            "portfolio_risk_scope":"ONE_RUN_WIDE_BOOK_SHARED_BY_ALL_SELECTED_SYMBOLS_AND_STRATEGIES",
            "execution_journal_events":len(execution_journal),
            "entry_events":sum(item["action"]=="ENTRY" for item in executions),
            "exit_events":sum(item["action"]=="EXIT" for item in executions),
            "skipped_events":len(skipped),
            "source":"Existing complete local bid/ask tick-bar archive; no downloads.",
            "profitability_claim":False,"live_trading_enabled":False,
        }
        with db_session() as conn:
            conn.execute("UPDATE algorithm_replay_runs SET status='COMPLETED',summary_json=? WHERE run_id=?",
                         (json.dumps(summary,sort_keys=True),run_id))
        return {"summary":summary,"decisions":decisions,"executions":executions,
                "skipped_executions":skipped,"execution_journal":execution_journal,
                "open_positions":open_positions,"simulated_only":True,"live_trading_enabled":False,
                "limitations":[
                    "Only existing complete provider-scoped local bid/ask tick bars are used; no history is downloaded.",
                    "Signals use completed bars and point-in-time facts available at the decision timestamp.",
                    "Fills use the next complete bar's last recorded quote after the decision cutoff; rows without an eligible quote timestamp are skipped.",
                    "An OHLC bar cannot identify the exact stop/target trigger tick; stop-first bar-touch detection exits at the bar's last recorded bid/ask quote, not at a guaranteed stop price.",
                    "Queue priority, latency, market impact, financing, broker rejection and guaranteed stop fills are not modelled.",
                    "Positions still open at the replay boundary are reported, not force-closed using a quote from the past.",
                    "Fixture correctness and these simulations are not evidence of profitability or live readiness.",
                ]}
    except Exception as exc:
        with db_session() as conn:
            conn.execute("UPDATE algorithm_replay_runs SET status='FAILED',summary_json=? WHERE run_id=?",
                         (json.dumps({"run_id":run_id,"status":"FAILED","error":str(exc)[:1500]},sort_keys=True),run_id))
        raise


def list_algorithm_replays(limit: int = 20) -> list[dict]:
    _persist_schema()
    with db_session() as conn:
        rows=conn.execute("SELECT * FROM algorithm_replay_runs ORDER BY created_at DESC LIMIT ?",
                          (max(1,min(int(limit),100)),)).fetchall()
    return [{"run_id":r["run_id"],"created_at":r["created_at"],"status":r["status"],
             "config":json.loads(r["config_json"]),"summary":json.loads(r["summary_json"])} for r in rows]


def get_algorithm_replay(run_id: str) -> dict | None:
    _persist_schema()
    with db_session() as conn:
        row=conn.execute("SELECT * FROM algorithm_replay_runs WHERE run_id=?",(run_id,)).fetchone()
        if not row:
            return None
        decisions=conn.execute(
            "SELECT decision_json FROM algorithm_replay_decisions WHERE run_id=? ORDER BY decision_time",
            (run_id,),
        ).fetchall()
        journal_rows=conn.execute(
            "SELECT payload_json FROM algorithm_replay_execution_journal WHERE run_id=? ORDER BY decision_time,recorded_at,journal_id",
            (run_id,),
        ).fetchall()
    journal=[json.loads(x["payload_json"]) for x in journal_rows]
    return {"run_id":row["run_id"],"created_at":row["created_at"],"status":row["status"],
            "config":json.loads(row["config_json"]),"summary":json.loads(row["summary_json"]),
            "decisions":[json.loads(x["decision_json"]) for x in decisions],
            "execution_journal":journal,
            "executions":[item for item in journal if item.get("action") in {"ENTRY","EXIT"}],
            "skipped_executions":[item for item in journal if item.get("action")=="SKIPPED"],
            "simulated_only":True,"live_trading_enabled":False}
