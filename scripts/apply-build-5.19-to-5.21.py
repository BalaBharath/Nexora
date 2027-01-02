from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "632afbb8e7a259c68e98cf82f1c798374a56de6e"
RELEASE = "Nexora Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal"

REPLAY_PATH = Path("apps/api/app/services/algorithm_replay.py")
MAIN_PATH = Path("apps/api/app/main.py")
README_PATH = Path("README.md")
DASHBOARD_PATH = Path("apps/dashboard/src/AlgorithmEnginePanel.tsx")
MANIFEST_PATH = Path("BUILD_MANIFEST.json")
APPLY_PATH = Path("scripts/apply-build-5.19-to-5.21.py")
AUDIT_PATH = Path("scripts/audit-build-5.19-to-5.21.py")
TEST_PATH = Path("tests/test_algorithm_replay_journal.py")
DOC_PATH = Path("docs/BUILDS_5.19_TO_5.21_HISTORICAL_PAPER_JOURNAL.md")
HANDOFF_PATH = Path("README-BUILDS-5.19-5.21.txt")


def fail(message: str) -> None:
    raise SystemExit(f"Build 5.19–5.21 apply stopped: {message}")


def run_git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True, encoding="utf-8",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        fail(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def patch_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        fail(f"{label}: expected one exact patch anchor, found {count}")
    return source.replace(old, new, 1)


def git_blob_hash(path: Path) -> str:
    return run_git("hash-object", "--", path.as_posix())


def main() -> None:
    if not ROOT.is_dir():
        fail("project root was not found")
    if run_git("branch", "--show-current") != "main":
        fail("expected branch main; switch to main before applying")
    head = run_git("rev-parse", "HEAD")
    if head != BASELINE:
        fail(f"expected exact baseline {BASELINE}, found {head}; update local main first")

    package_files = (APPLY_PATH, AUDIT_PATH, TEST_PATH, DOC_PATH, HANDOFF_PATH)
    for path in package_files:
        if not (ROOT / path).is_file():
            fail(f"required package file is missing: {path.as_posix()}")

    targets = (REPLAY_PATH, MAIN_PATH, README_PATH, DASHBOARD_PATH, MANIFEST_PATH)
    missing = [path.as_posix() for path in targets if not (ROOT / path).is_file()]
    if missing:
        fail("required project files are missing: " + ", ".join(missing))
    dirty = run_git("status", "--porcelain", "--", *(p.as_posix() for p in targets))
    if dirty:
        fail("target files already contain local changes; review/stash them first:\n" + dirty)

    for path in package_files:
        if path.suffix == ".py":
            try:
                ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path.as_posix())
            except SyntaxError as exc:
                fail(f"packaged Python syntax failed in {path}: {exc}")

    replay = (ROOT / REPLAY_PATH).read_text(encoding="utf-8")
    main_source = (ROOT / MAIN_PATH).read_text(encoding="utf-8")
    readme = (ROOT / README_PATH).read_text(encoding="utf-8")
    dashboard = (ROOT / DASHBOARD_PATH).read_text(encoding="utf-8")
    manifest = json.loads((ROOT / MANIFEST_PATH).read_text(encoding="utf-8"))

    if 'REPLAY_VERSION = "5.3.0"' not in replay:
        fail("algorithm replay is not at the expected 5.3.0 baseline")
    if 'version="5.18.0"' not in main_source or '"release": "5.18.0"' not in main_source:
        fail("expected both FastAPI and root release markers at 5.18.0")
    if "algorithm_replay_execution_journal" in replay:
        fail("execution journal table already exists; refusing duplicate patch")
    if "Inspect" in dashboard and "selectedRun" in dashboard:
        fail("dashboard replay inspection appears to be already applied")

    # Add an immutable replay execution journal to the existing replay schema.
    schema_anchor = '''        CREATE TRIGGER IF NOT EXISTS algorithm_replay_decisions_no_delete
          BEFORE DELETE ON algorithm_replay_decisions BEGIN SELECT RAISE(ABORT,'algorithm replay decisions are append-only'); END;
        """)'''
    schema_replacement = '''        CREATE TRIGGER IF NOT EXISTS algorithm_replay_decisions_no_delete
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
        """)'''
    replay = patch_once(replay, schema_anchor, schema_replacement, "execution journal schema")

    helper_anchor = '''def _validate_quote_bar(row: dict) -> None:
    for key in ("bid_open","ask_open","bid_high","ask_high","bid_low","ask_low",
                "bid_close","ask_close","mid_open","mid_high","mid_low","mid_close"):
        _price(row,key)
    if _price(row,"ask_open") < _price(row,"bid_open"):
        raise ValueError("Tick-derived ask is below bid.")
    if _price(row,"ask_close") < _price(row,"bid_close"):
        raise ValueError("Tick-derived close ask is below bid.")

'''
    helper_replacement = helper_anchor + '''\ndef _record_execution_journal(run_id: str, event: dict) -> dict:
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

'''
    replay = patch_once(replay, helper_anchor, helper_replacement, "execution journal writer")

    replay = patch_once(replay, 'REPLAY_VERSION = "5.3.0"', 'REPLAY_VERSION = "5.6.0"', "replay module version")

    config_anchor = '''    run_id=str(uuid4())
    created=datetime.now(timezone.utc).isoformat()
    config_data={'''
    config_replacement = '''    run_id=str(uuid4())
    created=datetime.now(timezone.utc).isoformat()
    # All selected symbols and strategies share one isolated Historical-Paper book.
    portfolio_key=f"historical-replay:{run_id}"
    config_data={'''
    replay = patch_once(replay, config_anchor, config_replacement, "run-scoped portfolio key")

    replay = patch_once(
        replay,
        '        "quantity_units":quantity,"engine_version":"5.2.0","replay_version":REPLAY_VERSION,\n',
        '        "quantity_units":quantity,"engine_version":"5.2.0","replay_version":REPLAY_VERSION,\n'
        '        "portfolio_key":portfolio_key,\n'
        '        "portfolio_scope":"ONE_RUN_WIDE_BOOK_SHARED_BY_ALL_SELECTED_SYMBOLS_AND_STRATEGIES",\n',
        "replay configuration lineage",
    )
    replay = patch_once(
        replay,
        '    decisions=[]; executions=[]; skipped=[]; open_positions=[]\n',
        '    decisions=[]; executions=[]; skipped=[]; open_positions=[]; execution_journal=[]\n',
        "execution journal accumulator",
    )

    skip_one = '''                    if quote_event_ms<=0:
                        skipped.append({"symbol":symbol,"strategy_id":strategy_id,
                                        "decision_time":decision_time,"reason":"NEXT_BAR_HAS_NO_RECORDED_QUOTE_TIMESTAMP"})
                        continue'''
    skip_one_new = '''                    if quote_event_ms<=0:
                        skipped_record={"action":"SKIPPED","symbol":symbol,"strategy_id":strategy_id,
                                        "decision_time":decision_time,"decision_id":decision["decision_id"],
                                        "snapshot_sha256":snapshot_hash,
                                        "reason":"NEXT_BAR_HAS_NO_RECORDED_QUOTE_TIMESTAMP"}
                        skipped.append(skipped_record)
                        execution_journal.append(_record_execution_journal(run_id,skipped_record))
                        continue'''
    replay = patch_once(replay, skip_one, skip_one_new, "missing quote journal record")

    skip_two = '''                    if quote_event_ms<decision_time_ms:
                        skipped.append({"symbol":symbol,"strategy_id":strategy_id,
                                        "decision_time":decision_time,"reason":"NEXT_QUOTE_PRECEDES_DATA_AVAILABILITY"})
                        continue'''
    skip_two_new = '''                    if quote_event_ms<decision_time_ms:
                        skipped_record={"action":"SKIPPED","symbol":symbol,"strategy_id":strategy_id,
                                        "decision_time":decision_time,"decision_id":decision["decision_id"],
                                        "snapshot_sha256":snapshot_hash,
                                        "reason":"NEXT_QUOTE_PRECEDES_DATA_AVAILABILITY"}
                        skipped.append(skipped_record)
                        execution_journal.append(_record_execution_journal(run_id,skipped_record))
                        continue'''
    replay = patch_once(replay, skip_two, skip_two_new, "pre-cutoff quote journal record")

    replay = patch_once(
        replay,
        '                                portfolio_key=f"{run_id}:{symbol}:{strategy_id}",\n',
        '                                portfolio_key=portfolio_key,\n',
        "run-wide exit portfolio key",
    )
    replay = patch_once(
        replay,
        '                            portfolio_key=f"{run_id}:{symbol}:{strategy_id}",\n',
        '                            portfolio_key=portfolio_key,\n',
        "run-wide entry portfolio key",
    )

    exit_anchor = '''                            executions.append({"symbol":symbol,"strategy_id":strategy_id,"action":"EXIT",
                                               "reason":reason,"order_id":fill["order"]["order_id"],
                                               "fill_id":fill["fill"]["fill_id"],"position_id":position["position_id"],
                                               "fill_model":"BAR_TOUCH_EXIT_AT_LAST_RECORDED_BID_ASK_STOP_FIRST" if trigger is not None else "NEXT_BAR_LAST_RECORDED_BID_ASK"})'''
    exit_replacement = '''                            execution_record={"symbol":symbol,"strategy_id":strategy_id,"action":"EXIT",
                                              "decision_time":decision_time,"decision_id":decision["decision_id"],
                                              "snapshot_sha256":snapshot_hash,"reason":reason,
                                              "order_id":fill["order"]["order_id"],
                                              "fill_id":fill["fill"]["fill_id"],"position_id":position["position_id"],
                                              "quote_time":quote_time,"fill_price":fill["fill"]["fill_price"],
                                              "fill_model":"BAR_TOUCH_EXIT_AT_LAST_RECORDED_BID_ASK_STOP_FIRST" if trigger is not None else "NEXT_BAR_LAST_RECORDED_BID_ASK"}
                            executions.append(execution_record)
                            execution_journal.append(_record_execution_journal(run_id,execution_record))'''
    replay = patch_once(replay, exit_anchor, exit_replacement, "exit execution journal")

    rejected_anchor = '''                        if order["order"]["status"]!="ACCEPTED":
                            skipped.append({"symbol":symbol,"strategy_id":strategy_id,
                                            "decision_time":decision_time,"reason":order.get("rejection_reason") or "ORDER_REJECTED"})
                            continue'''
    rejected_replacement = '''                        if order["order"]["status"]!="ACCEPTED":
                            skipped_record={"action":"SKIPPED","symbol":symbol,"strategy_id":strategy_id,
                                            "decision_time":decision_time,"decision_id":decision["decision_id"],
                                            "snapshot_sha256":snapshot_hash,
                                            "order_id":order["order"]["order_id"],
                                            "reason":order.get("rejection_reason") or "ORDER_REJECTED"}
                            skipped.append(skipped_record)
                            execution_journal.append(_record_execution_journal(run_id,skipped_record))
                            continue'''
    replay = patch_once(replay, rejected_anchor, rejected_replacement, "risk rejection journal")

    entry_anchor = '''                        executions.append({"symbol":symbol,"strategy_id":strategy_id,"action":"ENTRY",
                                            "order_id":fill["order"]["order_id"],"fill_id":fill["fill"]["fill_id"],
                                            "position_id":fill["position"]["position_id"],"fill_price":fill["fill"]["fill_price"],
                                            "quote_time":quote_time})'''
    entry_replacement = '''                        execution_record={"symbol":symbol,"strategy_id":strategy_id,"action":"ENTRY",
                                          "decision_time":decision_time,"decision_id":decision["decision_id"],
                                          "snapshot_sha256":snapshot_hash,
                                          "order_id":fill["order"]["order_id"],"fill_id":fill["fill"]["fill_id"],
                                          "position_id":fill["position"]["position_id"],
                                          "fill_price":fill["fill"]["fill_price"],"quote_time":quote_time,
                                          "fill_model":"NEXT_BAR_LAST_RECORDED_BID_ASK"}
                        executions.append(execution_record)
                        execution_journal.append(_record_execution_journal(run_id,execution_record))'''
    replay = patch_once(replay, entry_anchor, entry_replacement, "entry execution journal")

    open_anchor = '''                    open_positions.append({"symbol":symbol,"strategy_id":strategy_id,
                                            "position_id":position["position_id"],
                                            "open_quantity_units":position["open_quantity_units"],
                                            "reason":"NO_LATER_QUOTE_AVAILABLE_TO_CLOSE_AT_REPLAY_BOUNDARY"})'''
    open_replacement = '''                    open_positions.append({"symbol":symbol,"strategy_id":strategy_id,
                                            "position_id":position["position_id"],
                                            "portfolio_key":portfolio_key,
                                            "open_quantity_units":position["open_quantity_units"],
                                            "reason":"NO_LATER_QUOTE_AVAILABLE_TO_CLOSE_AT_REPLAY_BOUNDARY"})'''
    replay = patch_once(replay, open_anchor, open_replacement, "open-at-boundary portfolio provenance")

    summary_anchor = '''            "source_provider_id":provider_id,
            "source":"Existing complete local bid/ask tick-bar archive; no downloads.",
            "profitability_claim":False,"live_trading_enabled":False,'''
    summary_replacement = '''            "source_provider_id":provider_id,
            "portfolio_key":portfolio_key,
            "portfolio_risk_scope":"ONE_RUN_WIDE_BOOK_SHARED_BY_ALL_SELECTED_SYMBOLS_AND_STRATEGIES",
            "execution_journal_events":len(execution_journal),
            "entry_events":sum(item["action"]=="ENTRY" for item in executions),
            "exit_events":sum(item["action"]=="EXIT" for item in executions),
            "skipped_events":len(skipped),
            "source":"Existing complete local bid/ask tick-bar archive; no downloads.",
            "profitability_claim":False,"live_trading_enabled":False,'''
    replay = patch_once(replay, summary_anchor, summary_replacement, "run summary journal metrics")

    response_anchor = '''        return {"summary":summary,"decisions":decisions,"executions":executions,
                "skipped_executions":skipped,"open_positions":open_positions,'''
    response_replacement = '''        return {"summary":summary,"decisions":decisions,"executions":executions,
                "skipped_executions":skipped,"execution_journal":execution_journal,
                "open_positions":open_positions,"simulated_only":True,"live_trading_enabled":False,'''
    replay = patch_once(replay, response_anchor, response_replacement, "replay response journal fields")

    get_anchor = '''        decisions=conn.execute(
            "SELECT decision_json FROM algorithm_replay_decisions WHERE run_id=? ORDER BY decision_time",
            (run_id,),
        ).fetchall()
    return {"run_id":row["run_id"],"created_at":row["created_at"],"status":row["status"],
            "config":json.loads(row["config_json"]),"summary":json.loads(row["summary_json"]),
            "decisions":[json.loads(x["decision_json"]) for x in decisions]}'''
    get_replacement = '''        decisions=conn.execute(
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
            "simulated_only":True,"live_trading_enabled":False}'''
    replay = patch_once(replay, get_anchor, get_replacement, "replay detail journal retrieval")

    # Update the operator-facing Algorithm Engine panel.
    dashboard = patch_once(
        dashboard,
        '  limitations: string[]\n}',
        '  limitations: string[]\n  execution_journal?: Array<Record<string, any>>\n}',
        "dashboard replay result type",
    )
    dashboard = patch_once(
        dashboard,
        "  const [runs, setRuns] = useState<any[]>([])\n",
        "  const [runs, setRuns] = useState<any[]>([])\n  const [selectedRun, setSelectedRun] = useState<any | null>(null)\n",
        "dashboard selected replay state",
    )
    dashboard = patch_once(
        dashboard,
        '''  const refreshAll = async () => {
    setBusy(true)
    setError('')
    try { await refresh(); setMessage('Strategy catalogue, replay history and paper ledger refreshed.') }
    catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }
''',
        '''  const refreshAll = async () => {
    setBusy(true)
    setError('')
    try { await refresh(); setMessage('Strategy catalogue, replay history and paper ledger refreshed.') }
    catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  const inspectReplay = async (runId: string) => {
    setBusy(true)
    setError('')
    try {
      const detail = await api<any>(`/algorithm-engine/replays/${runId}`)
      setSelectedRun(detail)
    } catch (reason) {
      setError((reason as Error).message || 'Unable to inspect replay journal')
    } finally {
      setBusy(false)
    }
  }
''',
        "dashboard replay inspection handler",
    )
    dashboard = patch_once(
        dashboard,
        '<div><span className="nx-eyebrow">BUILD 5.3.0 / POINT-IN-TIME REPLAY</span><h2>Replay existing quote archive</h2></div>',
        '<div><span className="nx-eyebrow">BUILDS 5.19–5.21 / HISTORICAL PAPER JOURNAL</span><h2>Replay existing quote archive</h2></div>',
        "dashboard replay release label",
    )
    decision_table_anchor = '''          {result.decisions.length > 100 && <p className="data-footnote">Showing the first 100 of {result.decisions.length} decisions. The full run remains available through the replay API.</p>}
        </div>
        <p className="data-footnote">Profitability claim: {String(result.summary.profitability_claim)} · Live trading enabled: {String(result.summary.live_trading_enabled)}</p>'''
    decision_table_replacement = '''          {result.decisions.length > 100 && <p className="data-footnote">Showing the first 100 of {result.decisions.length} decisions. The full run remains available through the replay API.</p>}
        </div>
        <div className="nx-panel-title"><div><span className="nx-eyebrow">APPEND-ONLY AUDIT</span><h3>Historical execution journal</h3></div><span className="nx-muted">{result.execution_journal?.length ?? 0} events</span></div>
        <p className="data-footnote">Each ENTRY, EXIT or SKIPPED event links back to its decision ID, data snapshot hash and simulated paper ledger identifiers. This is a local simulation record, not a broker execution record.</p>
        <div className="nx-table-wrap">
          <table><thead><tr><th>Time (UTC)</th><th>Pair</th><th>Strategy</th><th>Action</th><th>Reason / fill model</th><th>Order / fill</th><th>Fill price</th></tr></thead>
            <tbody>{(result.execution_journal || []).slice(0, 100).map((item, index) => <tr key={item.journal_id || index}>
              <td>{item.decision_time}</td><td>{item.symbol}</td><td>{item.strategy_id}</td><td>{item.action}</td>
              <td>{item.reason || item.fill_model || '—'}</td><td><code>{item.order_id || item.fill_id || '—'}</code></td>
              <td>{item.fill_price == null ? '—' : fmt(item.fill_price, 6)}</td>
            </tr>})}</tbody>
          </table>
          {(result.execution_journal || []).length > 100 && <p className="data-footnote">Showing the first 100 journal events. The complete immutable journal is available by inspecting the replay run.</p>}
        </div>
        <p className="data-footnote">Run portfolio: <code>{result.summary.portfolio_key || '—'}</code> · Shared across all selected pairs and strategies.</p>
        <p className="data-footnote">Profitability claim: {String(result.summary.profitability_claim)} · Live trading enabled: {String(result.summary.live_trading_enabled)}</p>'''
    dashboard = patch_once(dashboard, decision_table_anchor, decision_table_replacement, "dashboard current run journal")

    runs_anchor = '''            <td>{fmt(item.summary?.decisions, 0)}</td><td>{fmt(item.summary?.simulated_executions, 0)}</td>
            <td>{item.status}</td>
          </tr>)}'''
    runs_replacement = '''            <td>{fmt(item.summary?.decisions, 0)}</td><td>{fmt(item.summary?.simulated_executions, 0)}</td>
            <td>{item.status}</td><td><button className="nx-secondary" onClick={() => void inspectReplay(item.run_id)} disabled={busy}>Inspect</button></td>
          </tr>)}'''
    dashboard = patch_once(dashboard, runs_anchor, runs_replacement, "dashboard replay inspect action")
    dashboard = patch_once(
        dashboard,
        '<table><thead><tr><th>Run</th><th>Created</th><th>Scope</th><th>Decisions</th><th>Simulated executions</th><th>Status</th></tr></thead>',
        '<table><thead><tr><th>Run</th><th>Created</th><th>Scope</th><th>Decisions</th><th>Simulated executions</th><th>Status</th><th>Journal</th></tr></thead>',
        "dashboard replay table header",
    )
    dashboard = patch_once(
        dashboard,
        '''        {!runs.length && <div className="nx-empty"><b>No replay runs recorded</b><small>Runs will appear here after a replay finishes.</small></div>}
      </div>
    </section>
  </>
}''',
        '''        {!runs.length && <div className="nx-empty"><b>No replay runs recorded</b><small>Runs will appear here after a replay finishes.</small></div>}
      </div>
    </section>
    {selectedRun && <section className="nx-panel">
      <div className="nx-panel-title"><div><span className="nx-eyebrow">SAVED REPLAY DETAIL</span><h2>Run execution journal</h2></div>
        <button className="nx-secondary" onClick={() => setSelectedRun(null)}>Close</button></div>
      <p className="data-footnote">{selectedRun.run_id} · {selectedRun.config?.portfolio_key || 'No portfolio key'} · {selectedRun.summary?.portfolio_risk_scope || 'Legacy replay scope'}</p>
      <div className="nx-table-wrap"><table><thead><tr><th>Time (UTC)</th><th>Pair</th><th>Strategy</th><th>Action</th><th>Reason / fill model</th><th>Order / fill</th><th>Fill price</th></tr></thead>
        <tbody>{(selectedRun.execution_journal || []).map((item: any, index: number) => <tr key={item.journal_id || index}>
          <td>{item.decision_time}</td><td>{item.symbol}</td><td>{item.strategy_id}</td><td>{item.action}</td>
          <td>{item.reason || item.fill_model || '—'}</td><td><code>{item.order_id || item.fill_id || '—'}</code></td>
          <td>{item.fill_price == null ? '—' : fmt(item.fill_price, 6)}</td>
        </tr>)}</tbody></table>
        {!(selectedRun.execution_journal || []).length && <div className="nx-empty"><b>No execution events</b><small>This run may contain only WAIT decisions or pre-journal history.</small></div>}
      </div>
      <p className="data-footnote">Decision records: {selectedRun.decisions?.length || 0} · Journal events: {selectedRun.execution_journal?.length || 0} · Live trading enabled: {String(selectedRun.live_trading_enabled)}</p>
    </section>}
  </>
}''',
        "dashboard saved replay detail section",
    )

    # The release marker is intentionally updated only after every exact source anchor matched.
    main_source = patch_once(main_source, 'version="5.18.0"', 'version="5.21.0"', "FastAPI release version")
    main_source = patch_once(main_source, '"release": "5.18.0"', '"release": "5.21.0"', "root release marker")
    readme = patch_once(
        readme,
        '**Release:** Builds 5.14–5.18 — Historical Archive Readiness Software',
        '**Release:** Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal',
        "README release marker",
    )
    prior_section = '## Nexora Builds 5.14–5.18 — Historical Archive Readiness Software'
    new_section = '''## Nexora Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal

This release strengthens the existing bid/ask Historical-Paper algorithm replay. Every simulated ENTRY/EXIT and every skipped execution is persisted in an append-only journal linked to its strategy decision, point-in-time snapshot hash and shared paper-ledger IDs. All selected symbols and strategies in one replay now share one isolated Historical-Paper portfolio key, so the existing position-count and per-pair limits apply to the entire run rather than separate symbol/strategy sub-books.

- **5.19:** One run-wide Historical-Paper risk book across selected pairs and strategies.
- **5.20:** Append-only, decision-linked ENTRY/EXIT/SKIPPED execution journal with quote time, fill model and paper-ledger identifiers.
- **5.21:** Replay detail API and Algorithm Engine UI inspection of current and previously saved execution journals.

The release does not add strategies, claim a profitability edge, start data downloads, alter the live quote adapter or add a broker order path. Existing bar-level stop/target assumptions and paper-fill limitations remain. The full Trading Cockpit integration is a later milestone.

'''
    readme = patch_once(readme, prior_section, new_section + prior_section, "README historical paper release section")

    # Validate all changed Python/TSX syntax shape before writing any project source.
    try:
        ast.parse(replay, filename=REPLAY_PATH.as_posix())
    except SyntaxError as exc:
        fail(f"patched algorithm replay syntax failed: {exc}")
    try:
        ast.parse(main_source, filename=MAIN_PATH.as_posix())
    except SyntaxError as exc:
        fail(f"patched API entry point syntax failed: {exc}")

    (ROOT / REPLAY_PATH).write_text(replay, encoding="utf-8", newline="\n")
    (ROOT / MAIN_PATH).write_text(main_source, encoding="utf-8", newline="\n")
    (ROOT / README_PATH).write_text(readme, encoding="utf-8", newline="\n")
    (ROOT / DASHBOARD_PATH).write_text(dashboard, encoding="utf-8", newline="\n")

    manifest["release"] = RELEASE
    manifest["baseline_branch"] = "main"
    manifest["baseline_commit"] = BASELINE
    files = manifest.setdefault("files", {})
    release_files = (
        REPLAY_PATH, MAIN_PATH, README_PATH, DASHBOARD_PATH,
        TEST_PATH, DOC_PATH, HANDOFF_PATH, APPLY_PATH, AUDIT_PATH,
    )
    for path in release_files:
        if not (ROOT / path).is_file():
            fail(f"release file is missing: {path.as_posix()}")
        files[path.as_posix()] = git_blob_hash(path)

    manifest["validation"] = {
        "build_5_19_run_wide_historical_portfolio_tests": "Must pass locally before approval",
        "build_5_20_append_only_execution_journal_tests": "Must pass locally before approval",
        "build_5_21_api_and_dashboard_inspection_tests": "Must pass locally before approval",
        "full_backend_pytest_suite": "Must pass scripts/run-tests.ps1 before approval",
        "dashboard_production_build": "Must pass scripts/run-tests.ps1 before approval",
        "source_manifest_audit": "Must pass scripts/audit-build-5.19-to-5.21.py before approval",
    }
    manifest["safety"] = {
        "provider_network_requests_during_apply": 0,
        "provider_network_requests_during_tests": 0,
        "historical_downloads": 0,
        "archive_writes_during_apply_or_tests": 0,
        "paper_orders_created_during_apply": 0,
        "paper_orders_in_tests": "Temporary pytest fixture database only",
        "broker_orders_sent_during_apply_or_tests": 0,
        "live_trading_enabled": False,
    }
    manifest["excluded"] = [
        ".data/", ".env", ".venv/", "node_modules/", "SQLite databases",
        "AWS/FRED/broker credentials", "downloaded market data", "Parquet archives",
        "MT5 terminal files", "generated replay reports",
    ]
    (ROOT / MANIFEST_PATH).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    errors = []
    for relative, expected in sorted(files.items()):
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            errors.append(f"unsafe:{relative}")
            continue
        target = ROOT / path
        if not target.is_file():
            errors.append(f"missing:{relative}")
            continue
        if git_blob_hash(path) != expected:
            errors.append(f"hash:{relative}")
    if errors:
        fail("manifest verification failed:\n" + "\n".join(errors))

    print("Applied Nexora Builds 5.19–5.21 — Historical-Paper Portfolio & Execution Journal.")
    print("All symbols and strategies in one replay now share a run-wide Historical-Paper portfolio key.")
    print("ENTRY, EXIT and SKIPPED events are stored in an append-only decision-linked execution journal.")
    print("Replay detail API and Algorithm Engine UI expose saved journal events.")
    print(f"Verified {len(files)} manifest Git blob hashes.")
    print("No provider request, historical download, archive write or broker order was made.")
    print("Next: focused tests, manifest audit, full pytest and dashboard production build; review before commit/push.")


if __name__ == "__main__":
    main()
