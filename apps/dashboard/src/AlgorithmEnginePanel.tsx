import { useEffect, useState } from 'react'
import { api, post } from './api'

type Strategy = {
  strategy_id: string
  name: string
  version: string
  description: string
  status: string
  parameters: Record<string, number>
  minimum_bars: number
}
type ReplayDecision = {
  symbol: string
  strategy_id: string
  decision: string
  decision_time: string
  decision_id: string
  snapshot_sha256: string
}
type ReplayResult = {
  summary: Record<string, any>
  decisions: ReplayDecision[]
  executions: Array<Record<string, any>>
  skipped_executions: Array<Record<string, any>>
  open_positions: Array<Record<string, any>>
  limitations: string[]
  execution_journal?: Array<Record<string, any>>
}
type EngineState = {
  orders: Array<Record<string, any>>
  positions: Array<Record<string, any>>
  fills: Array<Record<string, any>>
  events: Array<Record<string, any>>
  simulated_only: boolean
  live_trading_enabled: boolean
}
const PAIRS = ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD']
const TIMEFRAMES = ['1m', '5m', '15m', '30m', '1h', '4h', '1d']
const dateOnly = (value: unknown) => value ? String(value).slice(0, 10) : '—'
const fmt = (value: unknown, digits = 2) => {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed.toLocaleString(undefined, { maximumFractionDigits: digits }) : '—'
}

export default function AlgorithmEnginePanel() {
  const [strategies, setStrategies] = useState<Strategy[]>([])
  const [state, setState] = useState<EngineState | null>(null)
  const [runs, setRuns] = useState<any[]>([])
  const [selectedRun, setSelectedRun] = useState<any | null>(null)
  const [result, setResult] = useState<ReplayResult | null>(null)
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState('1h')
  const [startDate, setStartDate] = useState('2026-01-01')
  const [endDate, setEndDate] = useState('2026-12-31')
  const [provider, setProvider] = useState('dukascopy_s3')
  const [policy, setPolicy] = useState('SOURCE_TIMESTAMP_RECONSTRUCTION')
  const [delay, setDelay] = useState('1')
  const [commission, setCommission] = useState('2')
  const [slippage, setSlippage] = useState('0.5')
  const [quantity, setQuantity] = useState('10000')
  const [maxDecisions, setMaxDecisions] = useState('2000')
  const [selectedStrategies, setSelectedStrategies] = useState(['ema_trend', 'rsi_reversion'])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    const [catalog, paper, history] = await Promise.all([
      api<{ strategies: Strategy[] }>('/algorithm-engine/strategies'),
      api<EngineState>('/paper-engine/state?limit=50'),
      api<{ items: any[] }>('/algorithm-engine/replays?limit=10'),
    ])
    setStrategies(catalog.strategies ?? [])
    setState(paper)
    setRuns(history.items ?? [])
  }
  useEffect(() => {
    void refresh().catch(reason => setError((reason as Error).message))
  }, [])

  const toggleStrategy = (id: string) => {
    setSelectedStrategies(current => current.includes(id)
      ? current.filter(value => value !== id)
      : [...current, id])
  }

  const runReplay = async () => {
    setBusy(true)
    setError('')
    setMessage('')
    setResult(null)
    try {
      if (!selectedStrategies.length) throw new Error('Select at least one strategy.')
      const spanDays = Math.ceil((Date.parse(endDate) - Date.parse(startDate)) / 86400000) + 1
      if (!Number.isFinite(spanDays) || spanDays < 1) throw new Error('End date must be on or after start date.')
      if (spanDays > 365) throw new Error('One replay is limited to 365 days. Run the five-year protocol in non-overlapping yearly slices.')
      const response = await post('/algorithm-engine/replay', {
        symbols: [symbol], timeframe, start_date: startDate, end_date: endDate,
        provider_id: provider, strategy_ids: selectedStrategies,
        availability_policy: policy, source_delay_seconds: Number(delay),
        commission_bps_per_side: Number(commission), slippage_bps_per_side: Number(slippage),
        quantity_units: Number(quantity), max_decisions: Number(maxDecisions),
      }) as ReplayResult
      setResult(response)
      setMessage('Replay completed: ' + String(response.summary.decisions ?? 0) +
        ' decisions and ' + String(response.summary.simulated_executions ?? 0) + ' simulated executions.')
      await refresh()
    } catch (reason) {
      setError((reason as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const refreshAll = async () => {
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

  return <>
    <section className="nx-panel">
      <div className="nx-panel-title">
        <div><span className="nx-eyebrow">BUILD 5.2.0 / VERSIONED STRATEGIES</span><h2>Unified algorithm registry</h2></div>
        <button className="nx-secondary" onClick={() => void refreshAll()} disabled={busy}>Refresh</button>
      </div>
      <p className="data-footnote">Every baseline receives validated completed bars and emits LONG, SHORT or WAIT with an explanation, strategy version, configuration hash, data-snapshot hash and decision cutoff. These deterministic baselines are research-only, not trained models or probability estimates.</p>
      <div className="nx-table-wrap">
        <table><thead><tr><th>Strategy</th><th>Version</th><th>Minimum bars</th><th>Parameters</th><th>Status</th></tr></thead>
          <tbody>{strategies.map(item => <tr key={item.strategy_id}>
            <td><b>{item.name}</b><small>{item.description}</small><code>{item.strategy_id}</code></td>
            <td>{item.version}</td><td>{item.minimum_bars}</td>
            <td>{Object.entries(item.parameters || {}).map(([key, value]) => key + ': ' + value).join(' · ')}</td>
            <td><span className="nx-muted">{item.status}</span></td>
          </tr>)}</tbody>
        </table>
        {!strategies.length && <div className="nx-empty"><b>Strategy registry unavailable</b><small>Start the API and refresh this panel.</small></div>}
      </div>
    </section>

    <section className="nx-panel">
      <div className="nx-panel-title">
        <div><span className="nx-eyebrow">BUILDS 5.19–5.21 / HISTORICAL PAPER JOURNAL</span><h2>Replay existing quote archive</h2></div>
        <span className="nx-muted">Local archive only · no downloads</span>
      </div>
      <p className="data-footnote">The replay requires complete local bid/ask tick bars from one provider. It never fetches history. Each request is limited to 365 calendar days by the current archive reader, so five-year research must be run in audited, non-overlapping slices.</p>
      <div className="nx-toolbar">
        <label>Pair<select value={symbol} onChange={event => setSymbol(event.target.value)}>{PAIRS.map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Timeframe<select value={timeframe} onChange={event => setTimeframe(event.target.value)}>{TIMEFRAMES.map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Provider ID<input value={provider} onChange={event => setProvider(event.target.value)} /></label>
        <label>Availability policy<select value={policy} onChange={event => setPolicy(event.target.value)}>
          <option value="SOURCE_TIMESTAMP_RECONSTRUCTION">Source timestamp reconstruction</option>
          <option value="PUBLIC_INFORMATION_REPLAY">Public information replay</option>
          <option value="NEXORA_OBSERVED_REPLAY">Nexora observed replay</option>
        </select></label>
        <label>Start date<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)} /></label>
        <label>End date<input type="date" value={endDate} onChange={event => setEndDate(event.target.value)} /></label>
        <label>Source delay (seconds)<input type="number" min="0" max="3600" step="0.1" value={delay} onChange={event => setDelay(event.target.value)} /></label>
        <label>Commission (bps / side)<input type="number" min="0" max="1000" step="0.1" value={commission} onChange={event => setCommission(event.target.value)} /></label>
        <label>Slippage (bps / side)<input type="number" min="0" max="1000" step="0.1" value={slippage} onChange={event => setSlippage(event.target.value)} /></label>
        <label>Paper quantity (units)<input type="number" min="0.00000001" max="1000000000" value={quantity} onChange={event => setQuantity(event.target.value)} /></label>
        <label>Maximum decisions<input type="number" min="1" max="10000" value={maxDecisions} onChange={event => setMaxDecisions(event.target.value)} /></label>
      </div>
      <div className="nx-toolbar">
        <span className="nx-muted">Strategies</span>
        {strategies.map(item => <label key={item.strategy_id} className="nx-check">
          <input type="checkbox" checked={selectedStrategies.includes(item.strategy_id)} onChange={() => toggleStrategy(item.strategy_id)} />
          {item.name}
        </label>)}
      </div>
      <button className="nx-primary" onClick={() => void runReplay()} disabled={busy || !selectedStrategies.length}>
        {busy ? 'Processing…' : 'Run point-in-time paper replay'}
      </button>
      <p className="data-footnote">Signals use completed midpoint bars and capture fact IDs available at the cutoff. Historical fills use a later recorded quote. Protective stop/target exits are bar-level assumptions because OHLC cannot identify the exact intrabar trigger tick.</p>
      {message && <p className="data-footnote">{message}</p>}
      {error && <div className="nx-error">{error}</div>}
      {result && <>
        <div className="data-kpis data-kpis-compact">
          <div className="data-kpi"><span>Decisions</span><b>{fmt(result.summary.decisions, 0)}</b></div>
          <div className="data-kpi"><span>LONG</span><b>{fmt(result.summary.long_decisions, 0)}</b></div>
          <div className="data-kpi"><span>SHORT</span><b>{fmt(result.summary.short_decisions, 0)}</b></div>
          <div className="data-kpi"><span>WAIT</span><b>{fmt(result.summary.wait_decisions, 0)}</b></div>
          <div className="data-kpi"><span>Simulated executions</span><b>{fmt(result.summary.simulated_executions, 0)}</b></div>
          <div className="data-kpi"><span>Open at range end</span><b>{fmt(result.summary.open_positions_at_end, 0)}</b></div>
        </div>
        <div className="nx-table-wrap">
          <table><thead><tr><th>Decision time (UTC)</th><th>Strategy</th><th>Decision</th><th>Decision ID</th><th>Snapshot hash</th></tr></thead>
            <tbody>{result.decisions.slice(0, 100).map((item, index) => <tr key={item.decision_id + '-' + index}>
              <td>{item.decision_time}</td><td>{item.strategy_id}</td><td>{item.decision}</td>
              <td><code>{item.decision_id}</code></td><td><code>{item.snapshot_sha256.slice(0, 16)}…</code></td>
            </tr>)}</tbody>
          </table>
          {result.decisions.length > 100 && <p className="data-footnote">Showing the first 100 of {result.decisions.length} decisions. The full run remains available through the replay API.</p>}
        </div>
        <div className="nx-panel-title"><div><span className="nx-eyebrow">APPEND-ONLY AUDIT</span><h3>Historical execution journal</h3></div><span className="nx-muted">{result.execution_journal?.length ?? 0} events</span></div>
        <p className="data-footnote">Each ENTRY, EXIT or SKIPPED event links back to its decision ID, data snapshot hash and simulated paper ledger identifiers. This is a local simulation record, not a broker execution record.</p>
        <div className="nx-table-wrap">
          <table><thead><tr><th>Time (UTC)</th><th>Pair</th><th>Strategy</th><th>Action</th><th>Reason / fill model</th><th>Order / fill</th><th>Fill price</th></tr></thead>
            <tbody>{(result.execution_journal || []).slice(0, 100).map((item, index) => <tr key={item.journal_id || index}>
              <td>{item.decision_time}</td><td>{item.symbol}</td><td>{item.strategy_id}</td><td>{item.action}</td>
              <td>{item.reason || item.fill_model || '—'}</td><td><code>{item.order_id || item.fill_id || '—'}</code></td>
              <td>{item.fill_price == null ? '—' : fmt(item.fill_price, 6)}</td>
            </tr>)}</tbody>
          </table>
          {(result.execution_journal || []).length > 100 && <p className="data-footnote">Showing the first 100 journal events. The complete immutable journal is available by inspecting the replay run.</p>}
        </div>
        <p className="data-footnote">Run portfolio: <code>{result.summary.portfolio_key || '—'}</code> · Shared across all selected pairs and strategies.</p>
        <p className="data-footnote">Profitability claim: {String(result.summary.profitability_claim)} · Live trading enabled: {String(result.summary.live_trading_enabled)}</p>
        {result.limitations.map((item, index) => <p className="data-footnote" key={index}>• {item}</p>)}
      </>}
    </section>

    <section className="nx-panel">
      <div className="nx-panel-title"><div><span className="nx-eyebrow">BUILD 5.4.0 / SHARED PAPER LEDGER</span><h2>Paper orders and positions</h2></div><span className="nx-muted">Live-Paper + Historical-Paper</span></div>
      <p className="data-footnote">This shared ledger is used by the new algorithm replay. Live-Paper entries require the existing fresh MT5 quote source and portfolio risk governor. Historical-Paper entries require explicit archived quote provenance. Both are simulations.</p>
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Orders</span><b>{fmt(state?.orders.length, 0)}</b></div>
        <div className="data-kpi"><span>Fills</span><b>{fmt(state?.fills.length, 0)}</b></div>
        <div className="data-kpi"><span>Open / protected</span><b>{fmt((state?.positions || []).filter(item => ['OPEN', 'PROTECTED', 'PARTIALLY_CLOSED'].includes(item.status)).length, 0)}</b></div>
        <div className="data-kpi"><span>Real trading</span><b>Disabled</b></div>
      </div>
      <div className="nx-table-wrap">
        <table><thead><tr><th>Created</th><th>Mode</th><th>Pair</th><th>Side</th><th>Purpose</th><th>Quantity</th><th>Filled</th><th>Status</th></tr></thead>
          <tbody>{(state?.orders || []).slice(0, 30).map(item => <tr key={item.order_id}>
            <td>{dateOnly(item.created_at)}</td><td>{item.mode}</td><td>{item.symbol}</td><td>{item.side}</td>
            <td>{item.purpose}</td><td>{fmt(item.requested_quantity, 4)}</td><td>{fmt(item.filled_quantity, 4)}</td>
            <td>{item.status}{item.rejection_reason ? <small>{item.rejection_reason}</small> : null}</td>
          </tr>)}</tbody>
        </table>
        {!(state?.orders || []).length && <div className="nx-empty"><b>No new unified paper orders yet</b><small>Run a Historical-Paper replay from an existing local tick-bar archive, or use the connected Live-Paper research flow.</small></div>}
      </div>
      <div className="nx-table-wrap">
        <table><thead><tr><th>Opened</th><th>Mode</th><th>Pair</th><th>Side</th><th>Quantity</th><th>Remaining</th><th>Average entry</th><th>Status</th></tr></thead>
          <tbody>{(state?.positions || []).slice(0, 30).map(item => <tr key={item.position_id}>
            <td>{dateOnly(item.opened_at)}</td><td>{item.mode}</td><td>{item.symbol}</td><td>{item.side}</td>
            <td>{fmt(item.quantity_units, 4)}</td><td>{fmt(item.open_quantity_units, 4)}</td>
            <td>{fmt(item.average_entry_price, 6)}</td><td>{item.status}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>

    <section className="nx-panel">
      <div className="nx-panel-title"><div><span className="nx-eyebrow">REPLAY AUDIT</span><h2>Recent algorithm replays</h2></div></div>
      <div className="nx-table-wrap">
        <table><thead><tr><th>Run</th><th>Created</th><th>Scope</th><th>Decisions</th><th>Simulated executions</th><th>Status</th><th>Journal</th></tr></thead>
          <tbody>{runs.map(item => <tr key={item.run_id}>
            <td><code>{item.run_id}</code></td><td>{dateOnly(item.created_at)}</td>
            <td>{(item.config?.symbols || []).join(', ')} · {item.config?.timeframe}</td>
            <td>{fmt(item.summary?.decisions, 0)}</td><td>{fmt(item.summary?.simulated_executions, 0)}</td>
            <td>{item.status}</td><td><button className="nx-secondary" onClick={() => void inspectReplay(item.run_id)} disabled={busy}>Inspect</button></td>
          </tr>)}</tbody>
        </table>
        {!runs.length && <div className="nx-empty"><b>No replay runs recorded</b><small>Runs will appear here after a replay finishes.</small></div>}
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
}
