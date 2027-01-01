import { useCallback, useEffect, useState, type ChangeEvent } from 'react'
import { api, post } from './api'
import './automation-center.css'

type AnyRecord = Record<string, any>

const PAIRS = ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD']
type Mode = 'LIVE_REAL' | 'LIVE_PAPER' | 'HISTORICAL_PAPER'
const numberText = (value: unknown, digits = 2) => typeof value === 'number' && Number.isFinite(value)
  ? value.toLocaleString(undefined, { maximumFractionDigits: digits }) : '—'
const dateText = (value?: string) => value ? new Date(value).toLocaleString() : '—'

export default function AutomationCenterPanel({ mode }: { mode: Mode }) {
  const isLivePaper = mode === 'LIVE_PAPER'
  const [status, setStatus] = useState<AnyRecord | null>(null)
  const [control, setControl] = useState<AnyRecord>({})
  const [circuitDraft, setCircuitDraft] = useState<AnyRecord>({ account_equity_usd: 10000, daily_loss_limit_percent: 2, max_drawdown_percent: 5, enabled: true, acknowledge_baseline_reset: false })
  const [events, setEvents] = useState<AnyRecord[]>([])
  const [attempts, setAttempts] = useState<AnyRecord[]>([])
  const [council, setCouncil] = useState<AnyRecord | null>(null)
  const [recovery, setRecovery] = useState<AnyRecord | null>(null)
  const [forward, setForward] = useState<AnyRecord | null>(null)
  const [replays, setReplays] = useState<AnyRecord[]>([])
  const [archiveCoverage, setArchiveCoverage] = useState<AnyRecord | null>(null)
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState('1h')
  const [strategy, setStrategy] = useState('ema_trend')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = useCallback(async () => {
    setBusy(true)
    setError('')
    try {
      const results = await Promise.allSettled([
        api<AnyRecord>('/automation/status'),
        api<AnyRecord>('/automation/events?limit=25'),
        api<AnyRecord>('/automation/attempts?limit=15'),
        api<AnyRecord>('/automation/recovery/check'),
        api<AnyRecord>('/automation/forward-assessment/latest'),
        api<AnyRecord>('/automation/historical-replays?limit=10'),
      ])
      if (results[0].status === 'fulfilled') {
        setStatus(results[0].value)
        setControl(results[0].value.controls?.config || {})
        const policy = results[0].value.risk_circuit_breaker?.policy
        if (policy) setCircuitDraft((current: AnyRecord) => ({ ...current, account_equity_usd: policy.account_equity_usd, daily_loss_limit_percent: policy.daily_loss_limit_percent, max_drawdown_percent: policy.max_drawdown_percent, enabled: Boolean(policy.enabled) }))
      }
      if (results[1].status === 'fulfilled') setEvents(results[1].value.items || [])
      if (results[2].status === 'fulfilled') setAttempts(results[2].value.items || [])
      if (results[3].status === 'fulfilled') setRecovery(results[3].value)
      if (results[4].status === 'fulfilled') setForward(results[4].value?.report || null)
      if (results[5].status === 'fulfilled') setReplays(results[5].value.items || [])
      const failed = results.find(result => result.status === 'rejected') as PromiseRejectedResult | undefined
      if (failed) setError((failed.reason as Error)?.message || 'Some automation status data could not be loaded')
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => { void refresh() }, [refresh])

  const updateNumber = (key: string, value: string) => {
    setControl((current: AnyRecord) => ({ ...current, [key]: value === '' ? '' : Number(value) }))
  }

  const saveControls = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const saved = await post('/automation/control', control)
      setControl(saved.config || control)
      setMessage('Automation controls saved. Saving enabled=true does not start the worker; use Arm paper automation separately.')
      await refresh()
    } catch (reason) {
      setError((reason as Error).message || 'Unable to save automation controls')
    } finally { setBusy(false) }
  }

  const armWorker = async () => {
    if (!isLivePaper) { setError('Switch the top-level mode to Live-Paper before arming automated paper entries.'); return }
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/automation/worker/start', {})
      setMessage(`Paper automation worker: ${result.state}. The protection monitor remains separate; it is re-armed for existing protected positions when required.`)
      await refresh()
    } catch (reason) {
      setError((reason as Error).message || 'Paper automation could not be armed')
    } finally { setBusy(false) }
  }

  const stopWorker = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/automation/worker/stop', {})
      setMessage(`New automated entries stopped. Worker state: ${result.state}. Existing protected paper positions continue under the protection monitor if it is running.`)
      await refresh()
    } catch (reason) {
      setError((reason as Error).message || 'Unable to stop automation worker')
    } finally { setBusy(false) }
  }


  const configureCircuitBreaker = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      await post('/risk/circuit-breaker/configure', circuitDraft)
      setCircuitDraft((current: AnyRecord) => ({ ...current, acknowledge_baseline_reset: false }))
      setMessage('Realized daily-loss and drawdown circuit breaker saved. Review its baseline and status before arming automation.')
      await refresh()
    } catch (reason) { setError((reason as Error).message || 'Unable to configure the realized-risk circuit breaker') }
    finally { setBusy(false) }
  }

  const inspectCouncil = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await api<AnyRecord>('/automation/council/snapshot?timeframe=1m')
      setCouncil(result)
      setMessage(`Council evaluated ${result.candidate_count || 0} candidate(s); ${result.qualified_count || 0} qualified for separate risk review.`)
    } catch (reason) { setError((reason as Error).message || 'Council snapshot failed') }
    finally { setBusy(false) }
  }

  const reconcile = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/automation/recovery/reconcile', {})
      setRecovery(result)
      setMessage(`Local paper ledger reconciliation: ${result.status} · ${result.issue_count} issue(s). No automatic repairs were performed.`)
    } catch (reason) { setError((reason as Error).message || 'Reconciliation failed') }
    finally { setBusy(false) }
  }

  const checkLocalArchive = async () => {
    if (!startDate || !endDate) { setError('Select both a replay start date and end date.'); return }
    setBusy(true); setError(''); setMessage('')
    try {
      const query = new URLSearchParams({ symbols: symbol, timeframe, start_date: startDate, end_date: endDate })
      const result = await api<AnyRecord>(`/automation/historical-coverage?${query.toString()}`)
      setArchiveCoverage(result)
      const pair = result.pairs?.[0]
      setMessage(pair ? `${symbol}: ${pair.valid_bar_count} valid local ${timeframe} bars. ${pair.ready ? 'Ready for replay.' : 'At least 60 valid bars are required.'}` : 'No local coverage returned.')
    } catch (reason) { setError((reason as Error).message || 'Unable to inspect local historical coverage') }
    finally { setBusy(false) }
  }

  const runReplay = async () => {
    if (!startDate || !endDate) { setError('Select both a replay start date and end date.'); return }
    setBusy(true); setError(''); setMessage('')
    try {
      const query = new URLSearchParams({ symbols: symbol, timeframe, start_date: startDate, end_date: endDate })
      const coverage = await api<AnyRecord>(`/automation/historical-coverage?${query.toString()}`)
      setArchiveCoverage(coverage)
      if (!coverage.all_pairs_ready) {
        const detail = (coverage.pairs || []).map((item: AnyRecord) => `${item.symbol}: ${item.valid_bar_count}/${item.minimum_required} valid bars`).join('; ')
        throw new Error(`Insufficient local historical data. ${detail}. Import additional real history in Data Hub; no download was started.`)
      }
      const result = await post('/automation/historical-replays', {
        symbols: [symbol], timeframe, start_date: startDate, end_date: endDate,
        strategy_id: strategy, initial_capital: 10000, position_fraction: 0.10,
        cost_bps_per_side: 2, slippage_bps_per_side: 1,
        stop_loss_pct: 1, take_profit_pct: 2,
      })
      setMessage(`Historical replay saved: ${result.replay_id}. ${result.summary?.total_trade_records || 0} trade record(s) generated from existing local archive bars.`)
      await refresh()
    } catch (reason) { setError((reason as Error).message || 'Historical replay failed') }
    finally { setBusy(false) }
  }

  const assessForward = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/automation/forward-assessment', { minimum_trades: 30, minimum_active_days: 10 })
      setForward(result)
      setMessage(`Paper-forward assessment saved: ${result.status}. This is not real-execution approval.`)
    } catch (reason) { setError((reason as Error).message || 'Forward assessment failed') }
    finally { setBusy(false) }
  }

  const worker = status?.worker || {}
  const risk = status?.risk_circuit_breaker || {}
  const monitor = status?.protection_monitor || {}

  return <section className="ac-root">
    <div className="ac-banner"><b>LOCAL RESEARCH + SIMULATED PAPER AUTOMATION</b><span>Strategy council outputs are deterministic rule checks. Paper automation is OFF until explicitly enabled and armed. Real broker execution remains hard-disabled.</span></div>
    {!isLivePaper && <div className="ac-message info">Current top-level mode is {mode.replaceAll('_', ' ')}. Historical replay and evidence review remain available, but automated paper entries can only be armed in Live-Paper mode. Leaving this page or switching the top-level mode does not stop an already-running paper worker.</div>}
    {error && <div className="ac-message error">{error}</div>}
    {message && <div className="ac-message info">{message}</div>}

    <div className="ac-status-grid">
      <div><span>New-entry worker</span><strong>{worker.state || 'UNKNOWN'}</strong><small>{worker.running ? 'Currently running' : 'Not running'}</small></div>
      <div><span>Risk circuit breaker</span><strong>{risk.status || 'NOT_CONFIGURED'}</strong><small>{risk.configured && risk.enabled ? 'Configured and enabled' : 'Must be configured and enabled before arming'}</small></div>
      <div><span>Protection monitor</span><strong>{monitor.state || 'UNKNOWN'}</strong><small>{monitor.running ? 'Monitoring protected paper positions' : 'Not running'}</small></div>
      <div><span>Ledger reconciliation</span><strong>{recovery?.status || 'NOT_CHECKED'}</strong><small>{recovery ? `${recovery.issue_count || 0} issue(s)` : 'Run a check'}</small></div>
    </div>

    <section className="ac-panel">
      <div className="ac-heading"><div><span className="ac-eyebrow">BUILD 3.8–3.9</span><h2>Strategy council and global paper controls</h2><p>Specialist rule modules evaluate the candidate; portfolio and circuit-breaker gates remain independent.</p></div><button onClick={() => void inspectCouncil()} disabled={busy || !isLivePaper}>Inspect council</button></div>
      <div className="ac-controls-grid">
        <label className="ac-toggle"><input type="checkbox" checked={Boolean(control.enabled)} onChange={event => setControl((current: AnyRecord) => ({ ...current, enabled: event.target.checked }))} /><span><b>Enable paper automation policy</b><small>This only enables policy. It does not start a worker or submit a trade.</small></span></label>
        <label>Minimum rule strength<input type="number" min="0.1" max="0.99" step="0.01" value={control.minimum_rule_strength ?? 0.6} onChange={event => updateNumber('minimum_rule_strength', event.target.value)} /></label>
        <label>Maximum spread (bps)<input type="number" min="0.1" max="30" step="0.1" value={control.maximum_spread_bps ?? 5} onChange={event => updateNumber('maximum_spread_bps', event.target.value)} /></label>
        <label>Risk per trade (%)<input type="number" min="0.01" max="0.5" step="0.01" value={control.risk_percent ?? 0.25} onChange={event => updateNumber('risk_percent', event.target.value)} /></label>
        <label>Maximum open positions<input type="number" min="1" max="5" step="1" value={control.maximum_open_positions ?? 3} onChange={event => updateNumber('maximum_open_positions', event.target.value)} /></label>
        <label>Maximum automated trades / UTC day<input type="number" min="1" max="20" step="1" value={control.maximum_trades_per_utc_day ?? 5} onChange={event => updateNumber('maximum_trades_per_utc_day', event.target.value)} /></label>
        <label>Maximum quantity (base units)<input type="number" min="1" max="1000000" step="100" value={control.maximum_quantity_units ?? 10000} onChange={event => updateNumber('maximum_quantity_units', event.target.value)} /></label>
        <label>Stop distance (ATR multiple)<input type="number" min="0.5" max="5" step="0.1" value={control.stop_atr_multiple ?? 1.5} onChange={event => updateNumber('stop_atr_multiple', event.target.value)} /></label>
        <label>Target multiple (R)<input type="number" min="0.5" max="10" step="0.1" value={control.target_r_multiple ?? 2} onChange={event => updateNumber('target_r_multiple', event.target.value)} /></label>
        <label>Worker poll interval (seconds)<input type="number" min="3" max="60" step="1" value={control.poll_interval_seconds ?? 5} onChange={event => updateNumber('poll_interval_seconds', event.target.value)} /></label>
        <label>Protection monitor interval (seconds)<input type="number" min="1" max="60" step="1" value={control.protection_poll_interval_seconds ?? 2} onChange={event => updateNumber('protection_poll_interval_seconds', event.target.value)} /></label>
        <label>Slippage assumption (bps / side)<input type="number" min="0" max="100" step="0.1" value={control.slippage_bps ?? 1} onChange={event => updateNumber('slippage_bps', event.target.value)} /></label>
        <label>Commission assumption (bps / side)<input type="number" min="0" max="100" step="0.1" value={control.commission_bps_per_side ?? 1} onChange={event => updateNumber('commission_bps_per_side', event.target.value)} /></label>
      </div>
      <div className="ac-actions"><button onClick={() => void saveControls()} disabled={busy}>Save controls</button><button className="primary" onClick={() => void armWorker()} disabled={busy || worker.running || !control.enabled || !isLivePaper}>Arm paper automation</button><button className="danger" onClick={() => void stopWorker()} disabled={busy || (!worker.running && !control.enabled && worker.state !== 'PAUSED_ERROR')}>Stop new automated entries</button><button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh status</button></div>
      <div className="ac-risk-config">
        <div><b>Realized daily-loss and drawdown circuit breaker</b><small>Required independently before the automated paper worker can start. Uses USD-converted realized paper closes only.</small></div>
        <label>Paper equity baseline (USD)<input type="number" min="1" step="100" value={circuitDraft.account_equity_usd ?? 10000} onChange={event => setCircuitDraft((current: AnyRecord) => ({ ...current, account_equity_usd: Number(event.target.value) }))} /></label>
        <label>Daily realized-loss limit (%)<input type="number" min="0.1" max="20" step="0.1" value={circuitDraft.daily_loss_limit_percent ?? 2} onChange={event => setCircuitDraft((current: AnyRecord) => ({ ...current, daily_loss_limit_percent: Number(event.target.value) }))} /></label>
        <label>Maximum realized drawdown (%)<input type="number" min="0.1" max="50" step="0.1" value={circuitDraft.max_drawdown_percent ?? 5} onChange={event => setCircuitDraft((current: AnyRecord) => ({ ...current, max_drawdown_percent: Number(event.target.value) }))} /></label>
        <label className="ac-inline-check"><input type="checkbox" checked={Boolean(circuitDraft.enabled)} onChange={event => setCircuitDraft((current: AnyRecord) => ({ ...current, enabled: event.target.checked }))} />Enable realized-risk breaker</label>
        {risk.configured && <label className="ac-inline-check"><input type="checkbox" checked={Boolean(circuitDraft.acknowledge_baseline_reset)} onChange={event => setCircuitDraft((current: AnyRecord) => ({ ...current, acknowledge_baseline_reset: event.target.checked }))} />I explicitly acknowledge resetting the existing risk baseline when saving changes</label>}
        <button onClick={() => void configureCircuitBreaker()} disabled={busy}>Save circuit-breaker policy</button>
      </div>
      <p className="ac-footnote">Arming requires MT5 connected, fresh recorded data, PAPER_TRADING_ENABLED=true, the existing realized daily-loss/drawdown circuit breaker configured and enabled, a healthy local reconciliation, and a healthy protection monitor. Stopping new entries does not stop protection monitoring for existing protected positions.</p>
    </section>

    <section className="ac-panel">
      <div className="ac-heading"><div><span className="ac-eyebrow">BUILD 4.0</span><h2>Historical trade replay</h2><p>Uses historical bars already stored in your local `.data` archive. No provider download is started.</p></div><span className="ac-readonly">LOCAL DATA ONLY</span></div>
      <div className="ac-replay-controls">
        <label>Currency pair<select value={symbol} onChange={event => setSymbol(event.target.value)}>{PAIRS.map(pair => <option key={pair}>{pair}</option>)}</select></label>
        <label>Timeframe<select value={timeframe} onChange={event => setTimeframe(event.target.value)}>{['1m','5m','15m','30m','1h','4h','1d'].map(item => <option key={item}>{item}</option>)}</select></label>
        <label>Strategy<select value={strategy} onChange={event => setStrategy(event.target.value)}><option value="ema_trend">EMA trend</option><option value="rsi_reversion">RSI mean reversion</option></select></label>
        <label>Start date<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)} /></label>
        <label>End date<input type="date" value={endDate} onChange={event => setEndDate(event.target.value)} /></label>
        <button className="secondary" onClick={() => void checkLocalArchive()} disabled={busy}>Check local archive</button>
        <button onClick={() => void runReplay()} disabled={busy}>Run and save replay</button>
      </div>
      {archiveCoverage && <div className="ac-coverage">{(archiveCoverage.pairs || []).map((item: AnyRecord) => <div key={item.symbol}><b>{item.symbol}</b><span>{item.valid_bar_count}/{item.minimum_required} valid bars</span><strong className={item.ready ? 'ready' : 'blocked'}>{item.status}</strong><small>{item.first_bar || 'No first bar'} → {item.last_bar || 'No last bar'}</small></div>)}</div>}
      <div className="ac-list">{replays.slice(0, 8).map(run => <div className="ac-list-row" key={run.replay_id}><div><b>{(run.config?.symbols || []).join(', ')} · {run.config?.timeframe}</b><small>{run.config?.strategy_id} · {run.config?.start_date} → {run.config?.end_date} · {dateText(run.created_at)}</small></div><strong>{run.summary?.total_trade_records ?? 0} trades</strong></div>)}{!replays.length && <div className="ac-empty">No saved detailed replays yet. Local archive history is required before a replay can run.</div>}</div>
      <p className="ac-footnote">Each pair retains its own quote-currency P&L and equity curve; unlike quote currencies are not summed into a fictional USD portfolio. Stop-loss is assumed first when both stop and target are touched in one OHLC candle.</p>
    </section>

    <section className="ac-panel">
      <div className="ac-heading"><div><span className="ac-eyebrow">BUILDS 4.1–4.2</span><h2>Automated paper execution and operational recovery</h2><p>One process-local paper worker, idempotent candidate attempts and read-only consistency checks.</p></div><button className="secondary" onClick={() => void reconcile()} disabled={busy}>Run reconciliation</button></div>
      <div className="ac-status-grid compact">
        <div><span>Last cycle</span><strong>{dateText(worker.last_cycle_at)}</strong><small>{worker.cycle_count || 0} cycles</small></div>
        <div><span>Auto paper fills</span><strong>{worker.filled_count || 0}</strong><small>{worker.rejected_count || 0} candidate rejections</small></div>
        <div><span>Worker errors</span><strong>{worker.error_count || 0}</strong><small>{worker.last_error || 'No current worker error'}</small></div>
        <div><span>Reconciliation</span><strong>{recovery?.status || '—'}</strong><small>{recovery?.automatic_repairs_performed ? 'Repairs performed' : 'Read only · no automatic repairs'}</small></div>
      </div>
      {recovery && recovery.issues?.length > 0 && <div className="ac-issues">{recovery.issues.slice(0, 12).map((issue: AnyRecord, index: number) => <div key={`${issue.code}-${index}`}><b>{issue.severity} · {issue.code}</b><span>{issue.reason}</span></div>)}</div>}
      <div className="ac-list">{attempts.slice(0, 10).map(attempt => <div className="ac-list-row" key={attempt.attempt_id}><div><b>{attempt.symbol} · {attempt.direction} · {attempt.status}</b><small>{attempt.reason || attempt.candidate_id} · {dateText(attempt.created_at)}</small></div><span>{attempt.position_id ? `Position ${attempt.position_id.slice(0, 8)}` : 'No position'}</span></div>)}{!attempts.length && <div className="ac-empty">No automated paper attempts have been recorded.</div>}</div>
      <p className="ac-footnote">The worker does not run at startup, across multiple API processes or after a backend restart. Errors pause new entries. The existing protection monitor is a separate worker and continues after the new-entry worker stops. Reconciliation never modifies positions or orders.</p>
    </section>

    <section className="ac-panel">
      <div className="ac-heading"><div><span className="ac-eyebrow">BUILD 4.3</span><h2>Paper-forward validation</h2><p>Evaluate closed simulated trades before discussing any later promotion decision.</p></div><button onClick={() => void assessForward()} disabled={busy}>Assess paper evidence</button></div>
      {forward ? <>
        <div className="ac-assessment-status"><b>{forward.status || 'NO_STATUS'}</b><span>{forward.interpretation}</span></div>
        <div className="ac-status-grid compact">
          <div><span>Closed trades</span><strong>{forward.closed_trade_count ?? 0}</strong><small>Minimum {forward.minimum_evidence?.closed_trades ?? 30}</small></div>
          <div><span>Active days</span><strong>{forward.active_days_with_closes ?? 0}</strong><small>Minimum {forward.minimum_evidence?.active_days ?? 10}</small></div>
          <div><span>Win rate</span><strong>{numberText(forward.win_rate_pct, 2)}%</strong><small>Closed trades only</small></div>
          <div><span>Expectancy</span><strong>{numberText(forward.expectancy_bps_per_trade, 2)} bps</strong><small>Equal-weight return / trade</small></div>
          <div><span>Profit factor</span><strong>{numberText(forward.profit_factor, 2)}</strong><small>Normalized trade returns</small></div>
          <div><span>Normalized drawdown</span><strong>{numberText(forward.normalized_equal_weight_max_drawdown_pct, 2)}%</strong><small>Not account drawdown</small></div>
        </div>
      </> : <div className="ac-empty">No paper-forward report saved yet. Reports are generated from closed positions in the local Live-Paper ledger.</div>}
      <p className="ac-footnote">Even PAPER_REVIEW_CANDIDATE is only a prompt for human review. It is not proof of strategy validity, legal approval or authorization for real execution.</p>
    </section>

    <section className="ac-panel">
      <div className="ac-heading"><div><span className="ac-eyebrow">BUILD 3.8 AUDIT TRAIL</span><h2>Specialist council results and system events</h2><p>Inspect what was accepted, rejected, or paused and why.</p></div><button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh history</button></div>
      {council && <div className="ac-council-list">{(council.evaluations || []).slice(0, 12).map((row: AnyRecord, index: number) => <details key={`${row.candidate?.candidate_id}-${index}`}><summary><b>{row.symbol} · {row.candidate?.direction} · {row.decision}</b><span>Rule strength {numberText((row.candidate?.signal_strength || 0) * 100, 1)}/100 · {row.supportive_votes} supporting votes</span></summary><p>{row.decision_reason}</p><div className="ac-agent-votes">{(row.agents || []).map((agent: AnyRecord) => <div key={agent.agent_id}><b>{agent.label} · {agent.status}</b><small>{agent.reason}</small></div>)}</div></details>)}</div>}
      <div className="ac-list">{events.slice(0, 20).map(event => <div className="ac-list-row" key={event.event_id}><div><b>{event.event_type} · {event.status}{event.symbol ? ` · ${event.symbol}` : ''}</b><small>{event.reason || 'See event payload'} · {dateText(event.event_time)}</small></div></div>)}{!events.length && <div className="ac-empty">No automation events recorded yet.</div>}</div>
    </section>
    <div className="ac-final-note"><b>Execution boundary</b><span>Builds 3.8–4.3 add deterministic research council, separately gated automated Live-Paper entries, historical replay, local recovery checks and paper-forward evidence. There is no broker account read, real-order endpoint or real execution. Historical bars must already exist locally; no history is downloaded by this release.</span></div>
  </section>
}
