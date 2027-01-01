import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { api, post } from './api'
import DataHub from './DataHub'
import LiveMarketPanel from './LiveMarketPanel'
import LiveFeedHealthPanel from './LiveFeedHealthPanel'
import LiveMicrostructurePanel from './LiveMicrostructurePanel'
import LiveRecorderPanel from './LiveRecorderPanel'
import LivePaperPanel from './LivePaperPanel'
import LiveIntelligencePanel from './LiveIntelligencePanel'
/* NEXORA_BUILD_3_5_0_TRADING_COCKPIT */
import TradingCockpit from './TradingCockpit'
/* NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL */
import OpportunityJournalPanel from './OpportunityJournalPanel'
/* NEXORA_BUILDS_3_8_TO_4_3 */
import AutomationCenterPanel from './AutomationCenterPanel'
import ResearchProtocolPanel from './ResearchProtocolPanel'
import AlgorithmEnginePanel from './AlgorithmEnginePanel'

type Mode = 'LIVE_REAL' | 'LIVE_PAPER' | 'HISTORICAL_PAPER'
type Page = 'Automation Center' | 'Trading Cockpit' | 'Overview' | 'Market Monitor' | 'Intelligence' | 'Decision Flow' | 'Opportunity Board' | 'Portfolio & Risk' | 'News & Events' | 'Research Lab' | 'Research Protocol' | 'Algorithm Engine' | 'Data Hub' | 'System Health'
type NavItem = { page: Page; description: string; group: string }

type Agent = { id: string; name: string; parent: string | null; status: string; description: string }

const navigation: NavItem[] = [
  { page: 'Trading Cockpit', description: 'Unified chart, market context and paper ledger', group: 'Workspace' },
  { page: 'Overview', description: 'System snapshot and activity', group: 'Workspace' },
  { page: 'Market Monitor', description: 'Forex pair and dataset coverage', group: 'Workspace' },
  { page: 'Intelligence', description: 'Agent hierarchy and runtime traces', group: 'Intelligence' },
  { page: 'Decision Flow', description: 'Decision audit trail', group: 'Intelligence' },
  { page: 'Opportunity Board', description: 'Eligible and rejected candidates', group: 'Intelligence' },
  { page: 'Automation Center', description: 'Strategy council, paper automation, replay and readiness', group: 'Execution' },
  { page: 'Portfolio & Risk', description: 'Paper positions and risk controls', group: 'Execution' },
  { page: 'Research Lab', description: 'Hypotheses and model registry', group: 'Research' },
  { page: 'Research Protocol', description: 'Provider setup and five-year validation controls', group: 'Research' },
  { page: 'Algorithm Engine', description: 'Versioned strategies, point-in-time replay and unified paper ledger', group: 'Research' },
  { page: 'News & Events', description: 'News and macro event archive', group: 'Research' },
  { page: 'Data Hub', description: 'Imports, data quality and provenance', group: 'Data' },
  { page: 'System Health', description: 'Runtime, storage and recovery status', group: 'System' },
]

const modeOptions: { value: Mode; label: string; short: string; description: string }[] = [
  { value: 'LIVE_REAL', label: 'Live · Real', short: 'REAL', description: 'Real broker execution. Locked until a supported broker, legal venue and risk gates are configured.' },
  { value: 'LIVE_PAPER', label: 'Live · Paper', short: 'LIVE PAPER', description: 'MT5 quote bridge, continuous tick recorder, live-quote paper fills and read-only strategy research.' },
  { value: 'HISTORICAL_PAPER', label: 'Historical · Paper', short: 'HISTORICAL', description: 'Replay stored historical bars and simulate decisions and fills without sending orders to a broker.' },
]

const fmt = (value: unknown, digits = 2) => typeof value === 'number' && Number.isFinite(value)
  ? value.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: digits })
  : '—'
const money = (value: unknown) => fmt(value, 2)
const datePart = (value: string | undefined) => value ? value.slice(0, 10) : ''

function Icon({ name }: { name: string }) {
  const common = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true as const }
  switch (name) {
    case 'menu': return <svg {...common}><path d="M4 6h16M4 12h16M4 18h16" /></svg>
    case 'close': return <svg {...common}><path d="m6 6 12 12M18 6 6 18" /></svg>
    case 'refresh': return <svg {...common}><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.6 9A7 7 0 0 1 18 6l2 6M4 12l2 6a7 7 0 0 0 12.4-3"/></svg>
    case 'logout': return <svg {...common}><path d="M10 17 15 12 10 7M15 12H3M21 4v16" /></svg>
    case 'arrow': return <svg {...common}><path d="M7 17 17 7M8 7h9v9" /></svg>
    case 'shield': return <svg {...common}><path d="M12 3 20 6v5c0 5-3.4 8.4-8 10-4.6-1.6-8-5-8-10V6l8-3Z"/><path d="m9 12 2 2 4-4"/></svg>
    case 'pulse': return <svg {...common}><path d="M3 12h4l2.2-6 4.2 12 2.2-6H21"/></svg>
    case 'brain': return <svg {...common}><path d="M12 4a3 3 0 0 0-5.7 1.2A3.5 3.5 0 0 0 4 11.5a3.5 3.5 0 0 0 2.8 5.8A3.2 3.2 0 0 0 12 20M12 4a3 3 0 0 1 5.7 1.2A3.5 3.5 0 0 1 20 11.5a3.5 3.5 0 0 1-2.8 5.8A3.2 3.2 0 0 1 12 20M12 4v16M7 9h3M14 14h3"/></svg>
    case 'chart': return <svg {...common}><path d="M3 3v18h18M6 15l4-4 3 2 6-7"/></svg>
    case 'database': return <svg {...common}><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7"/></svg>
    default: return <svg {...common}><circle cx="12" cy="12" r="8" /></svg>
  }
}

function Status({ value }: { value?: string }) {
  const text = value || 'UNKNOWN'
  return <span className={`nx-status ${text.toLowerCase().replaceAll('_', '-')}`}>{text.replaceAll('_', ' ')}</span>
}

function PageHeading({ eyebrow, title, subtitle }: { eyebrow: string; title: string; subtitle: string }) {
  return <div className="nx-page-heading"><div className="nx-eyebrow">{eyebrow}</div><h1>{title}</h1><p>{subtitle}</p></div>
}

function Metric({ label, value, note, accent }: { label: string; value: string | number; note?: string; accent?: string }) {
  return <div className={`nx-metric ${accent || ''}`}><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</div>
}

function Empty({ title, detail }: { title: string; detail: string }) {
  return <div className="nx-empty"><span className="nx-empty-mark">N</span><b>{title}</b><small>{detail}</small></div>
}

function App() {
  const [page, setPage] = useState<Page>('Overview')
  const [mode, setMode] = useState<Mode>('HISTORICAL_PAPER')
  const [menuOpen, setMenuOpen] = useState(false)
  const [data, setData] = useState<any>({})
  const [busy, setBusy] = useState(false)
  const [runningHistorical, setRunningHistorical] = useState(false)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const [timeframe, setTimeframe] = useState('1h')
  const [historySymbols, setHistorySymbols] = useState<string[]>([])
  const [selectionInitialized, setSelectionInitialized] = useState(false)
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [initialCapital, setInitialCapital] = useState('100000')
  const [strategy, setStrategy] = useState('ema_trend')
  const [costBps, setCostBps] = useState('2')
  const [slippageBps, setSlippageBps] = useState('1')
  const [allocationPct, setAllocationPct] = useState('10')
  const [riskControlsEnabled, setRiskControlsEnabled] = useState(false)
  const [stopLossPct, setStopLossPct] = useState('1')
  const [takeProfitPct, setTakeProfitPct] = useState('2')
  const [riskPerTradePct, setRiskPerTradePct] = useState('0.5')
  const [dailyLossLimitPct, setDailyLossLimitPct] = useState('3')
  const [maxDrawdownLimitPct, setMaxDrawdownLimitPct] = useState('10')
  const [historicalResult, setHistoricalResult] = useState<any>(null)
  const [historicalRuns, setHistoricalRuns] = useState<any[]>([])
  const [selectedSymbol, setSelectedSymbol] = useState('EURUSD')
  const [selectedTimeframe, setSelectedTimeframe] = useState('1h')

  const refresh = useCallback(async () => {
    try {
      const [overview, agents, agentRuns, opportunities, decisions, events, paper, experiments, backtests, recovery, metrics, instruments, coverage, historical] = await Promise.all([
        api('/overview'), api('/agents'), api('/agent-runs'), api('/opportunities'), api('/decisions'), api('/events'), api('/paper/state'),
        api('/research/experiments'), api('/backtests'), api('/recovery/status'), api('/system/metrics'), api('/instruments'),
        api('/market/coverage'), api('/historical-paper/runs'),
      ])
      setData({ overview, agents: agents.items || [], agentRuns: agentRuns.items || [], opportunities: opportunities.items || [], decisions: decisions.items || [], events: events.items || [], paper, experiments: experiments.items || [], backtests: backtests.items || [], recovery, metrics, instruments: instruments.items || [], coverage: coverage.items || [] })
      setHistoricalRuns(historical.items || [])
      setError('')
    } catch (reason) {
      setError((reason as Error).message || 'Unable to reach the Nexora API')
    }
  }, [])

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 15000)
    return () => window.clearInterval(timer)
  }, [refresh])

  useEffect(() => {
    if (menuOpen) {
      const closeOnEscape = (event: KeyboardEvent) => { if (event.key === 'Escape') setMenuOpen(false) }
      window.addEventListener('keydown', closeOnEscape)
      return () => window.removeEventListener('keydown', closeOnEscape)
    }
  }, [menuOpen])

  const currentCoverage = useMemo(() => (data.coverage || []).filter((item: any) => item.timeframe === timeframe), [data.coverage, timeframe])
  const availableSymbols = useMemo<string[]>(() => Array.from(new Set<string>(currentCoverage.map((item: any): string => String(item.symbol)))).sort(), [currentCoverage])

  useEffect(() => {
    if (!startDate && data.coverage?.length) {
      const dates = data.coverage.map((item: any) => datePart(item.first_timestamp)).filter(Boolean).sort()
      if (dates.length) setStartDate(dates[0])
    }
    if (!endDate && data.coverage?.length) {
      const dates = data.coverage.map((item: any) => datePart(item.last_timestamp)).filter(Boolean).sort()
      if (dates.length) setEndDate(dates[dates.length - 1])
    }
  }, [data.coverage, startDate, endDate])

  useEffect(() => {
    if (availableSymbols.length && !selectionInitialized) {
      setHistorySymbols(availableSymbols)
      setSelectionInitialized(true)
    }
  }, [availableSymbols, selectionInitialized])

  const notify = (message: string) => {
    setToast(message)
    window.setTimeout(() => setToast(''), 3200)
  }

  const perform = async (message: string, action: () => Promise<any>) => {
    setBusy(true)
    setError('')
    try {
      await action()
      notify(message)
      await refresh()
    } catch (reason) {
      setError((reason as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const loadDemo = () => perform('Synthetic sample bars loaded. They are not real market history.', () => post('/demo/load'))

  const runHistorical = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (mode !== 'HISTORICAL_PAPER') return
    setRunningHistorical(true)
    setError('')
    setHistoricalResult(null)
    try {
      const result = await post('/historical-paper/run', {
        symbols: historySymbols,
        timeframe,
        start_date: startDate,
        end_date: endDate,
        initial_capital: Number(initialCapital),
        strategy_id: strategy,
        cost_bps_per_side: Number(costBps),
        slippage_bps_per_side: Number(slippageBps),
        position_fraction: Number(allocationPct) / 100,
        risk_controls_enabled: riskControlsEnabled,
        stop_loss_pct: Number(stopLossPct),
        take_profit_pct: Number(takeProfitPct),
        risk_per_trade_pct: Number(riskPerTradePct),
        daily_loss_limit_pct: Number(dailyLossLimitPct),
        max_drawdown_limit_pct: Number(maxDrawdownLimitPct),
      })
      setHistoricalResult(result)
      notify('Historical paper simulation completed')
      await refresh()
    } catch (reason) {
      setError((reason as Error).message)
    } finally {
      setRunningHistorical(false)
    }
  }

  const selectPage = (nextPage: Page) => {
    setPage(nextPage)
    setMenuOpen(false)
  }

  const chooseMode = (nextMode: Mode) => {
    setMode(nextMode)
    setPage('Overview')
    if (nextMode === 'LIVE_REAL') notify('Live-real mode is locked. No broker order route exists in this build.')
  }

  const renderHistoricalPaper = () => (
    <>
      <PageHeading eyebrow="SIMULATION CONTROL ROOM" title="Historical paper trading" subtitle="Select Forex pairs and the date window. Nexora replays completed bars, evaluates its currently implemented baseline strategies and simulates fills. No broker orders are sent." />
      <div className="nx-callout"><Icon name="shield" /><div><b>Historical-only simulation</b><span>Only data already stored in the Nexora archive is used. Missing dates are not invented or forward-filled. Each selected market receives an equal sub-account; the allocation setting limits the notional used for each entry.</span></div></div>
      <form className="nx-panel nx-historical-form" onSubmit={runHistorical}>
        <div className="nx-panel-title"><div><span className="nx-eyebrow">RUN CONFIGURATION</span><h2>Choose the replay window</h2></div><Status value={currentCoverage.length ? 'DATA_AVAILABLE' : 'NO_DATA'} /></div>
        <div className="nx-form-grid">
          <label>Start date<input type="date" value={startDate} max={endDate || undefined} onChange={event => setStartDate(event.target.value)} required /></label>
          <label>End date<input type="date" value={endDate} min={startDate || undefined} onChange={event => setEndDate(event.target.value)} required /></label>
          <label>Timeframe<select value={timeframe} onChange={event => { const next = event.target.value; setTimeframe(next); setHistorySymbols(current => current.filter(symbol => (data.coverage || []).some((item: any) => item.symbol === symbol && item.timeframe === next))) }}>{['1m', '5m', '15m', '1h', '4h', '1d'].map(value => <option key={value} value={value}>{value}</option>)}</select></label>
          <label>Strategy<select value={strategy} onChange={event => setStrategy(event.target.value)}><option value="ema_trend">EMA trend cross</option><option value="rsi_reversion">RSI mean reversion</option></select></label>
          <label>Starting capital (simulation units)<input type="number" min="1" step="any" value={initialCapital} onChange={event => setInitialCapital(event.target.value)} required /></label>
          <label>Capital allocation per entry (%)<input type="number" min="1" max="50" step="1" value={allocationPct} onChange={event => setAllocationPct(event.target.value)} required /></label>
          <label>Execution cost per side (bps)<input type="number" min="0" max="1000" step="0.1" value={costBps} onChange={event => setCostBps(event.target.value)} required /></label>
          <label>Slippage per side (bps)<input type="number" min="0" max="1000" step="0.1" value={slippageBps} onChange={event => setSlippageBps(event.target.value)} required /></label>
        </div>
        <div className="nx-risk-config">
          <label className="nx-checkbox-option"><input type="checkbox" checked={riskControlsEnabled} onChange={event => setRiskControlsEnabled(event.target.checked)} /> Enable historical protective and risk controls</label>
          {riskControlsEnabled && <div className="nx-form-grid">
            <label>Stop-loss distance (%)<input type="number" min="0.01" max="20" step="0.01" value={stopLossPct} onChange={event => setStopLossPct(event.target.value)} required /></label>
            <label>Take-profit distance (%)<input type="number" min="0.01" max="100" step="0.01" value={takeProfitPct} onChange={event => setTakeProfitPct(event.target.value)} required /></label>
            <label>Risk budget per trade (%)<input type="number" min="0.01" max="2" step="0.01" value={riskPerTradePct} onChange={event => setRiskPerTradePct(event.target.value)} required /></label>
            <label>Daily realized-loss stop (%)<input type="number" min="0.01" max="50" step="0.01" value={dailyLossLimitPct} onChange={event => setDailyLossLimitPct(event.target.value)} required /></label>
            <label>Maximum realized drawdown stop (%)<input type="number" min="0.01" max="90" step="0.01" value={maxDrawdownLimitPct} onChange={event => setMaxDrawdownLimitPct(event.target.value)} required /></label>
            <p className="data-footnote">Sizing uses risk budget divided by stop distance, then is capped by the existing capital-allocation setting. Stops are checked on OHLC bars; if stop and target are both hit in one candle, stop-loss is assumed first.</p>
          </div>}
        </div>
        <div className="nx-market-picker">
          <div><span className="nx-eyebrow">FOREX PAIRS WITH STORED DATA</span><h3>Select currency pairs to include</h3><p>Only configured Forex pairs with archived bars for the selected timeframe appear here.</p></div>
          {availableSymbols.length ? <div className="nx-symbol-grid">{availableSymbols.map((symbol: string) => <label className={`nx-symbol-option ${historySymbols.includes(symbol) ? 'selected' : ''}`} key={symbol}><input type="checkbox" checked={historySymbols.includes(symbol)} onChange={event => setHistorySymbols(current => event.target.checked ? [...current, symbol] : current.filter(item => item !== symbol))} /><span>{symbol}</span></label>)}</div> : <Empty title="No stored bars for this timeframe" detail="Import historical CSV data through Data Hub or load the synthetic sample to test the workflow." />}
        </div>
        <div className="nx-form-footer"><div className="nx-reserve-note"><b>{100 - Number(allocationPct || 0)}% reserve policy</b><span>Unallocated capital is kept out of each simulated entry. This is not a broker margin calculation.</span></div><button className="nx-primary" type="submit" disabled={runningHistorical || busy || historySymbols.length === 0 || !startDate || !endDate || Number(initialCapital) <= 0 || new Date(startDate) > new Date(endDate)}>{runningHistorical ? 'Replaying historical bars…' : 'Run historical paper'}</button></div>
      </form>
      {historicalResult && <section className="nx-results">
        <div className="nx-panel-title"><div><span className="nx-eyebrow">LATEST SIMULATION</span><h2>Performance summary</h2></div><Status value="COMPLETED" /></div>
        <div className="nx-result-grid">
          <Metric label="Starting capital" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.initial_capital, 2) : money(historicalResult.initial_capital)} note={historicalResult.risk_controls_enabled ? "Abstract units (not USD)" : "Simulation units"} />
          <Metric label="Gross profit" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.gross_profit, 2) : money(historicalResult.gross_profit)} accent="positive" />
          <Metric label="Gross loss" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.gross_loss, 2) : money(historicalResult.gross_loss)} accent="negative" />
          <Metric label="Total costs" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.total_costs, 2) : money(historicalResult.total_costs)} note="Cost + slippage" />
          <Metric label="Net P&L" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.net_pnl, 2) : money(historicalResult.net_pnl)} accent={historicalResult.net_pnl >= 0 ? 'positive' : 'negative'} note={`${fmt(historicalResult.net_return_pct, 2)}% return${historicalResult.risk_controls_enabled ? ' · abstract units' : ''}`} />
          <Metric label="Ending balance" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.ending_capital, 2) : money(historicalResult.ending_capital)} />
          <Metric label="Executed trades" value={fmt(historicalResult.trade_count, 0)} note={`${fmt(historicalResult.winning_trades, 0)} wins · ${fmt(historicalResult.losing_trades, 0)} losses`} />
          <Metric label="Markets processed" value={`${historicalResult.processed_symbols?.length || 0}/${historicalResult.requested_symbols?.length || 0}`} note={`${historicalResult.skipped_symbols?.length || 0} skipped`} />
        </div>
        <div className="nx-result-foot"><span>{historicalResult.start_date} → {historicalResult.end_date} · {historicalResult.timeframe}</span><span>Allocation per entry: {fmt(historicalResult.position_fraction * 100, 0)}% · No order list displayed</span></div>
        {historicalResult.risk_controls_enabled && <section className="nx-panel"><div className="nx-panel-title"><div><span className="nx-eyebrow">HISTORICAL RISK MODE</span><h2>Per-pair simulation results</h2></div></div><p className="data-footnote">Each pair is simulated in abstract capital units. Contract size, pip value, quote-currency conversion and broker-account currency are not modeled.</p><div className="nx-table-wrap"><table><thead><tr><th>Pair</th><th>Net result (units)</th><th>Ending units</th><th>Trades</th><th>Max per-pair drawdown</th><th>SL exits</th><th>TP exits</th></tr></thead><tbody>{(historicalResult.per_symbol_results || []).map((item: any) => <tr key={item.symbol}><td><b>{item.symbol}</b></td><td>{fmt(item.net_pnl_units, 2)}</td><td>{fmt(item.ending_capital_units, 2)}</td><td>{fmt(item.trade_count, 0)}</td><td>{fmt(item.max_drawdown_pct, 2)}%</td><td>{item.stop_loss_exits}</td><td>{item.take_profit_exits}</td></tr>)}</tbody></table></div></section>}
        {historicalResult.skipped_symbols?.length > 0 && <div className="nx-inline-warning">Not processed: {historicalResult.skipped_symbols.map((item: any) => `${item.symbol} (${item.reason})`).join(' · ')}</div>}
      </section>}
      <section className="nx-panel nx-history-panel"><div className="nx-panel-title"><div><span className="nx-eyebrow">SAVED RUNS</span><h2>Previous simulations</h2></div><span className="nx-muted">Summary only · no order details</span></div>{historicalRuns.length ? historicalRuns.slice(0, 8).map((run: any) => <div className="nx-run-row" key={run.backtest_id}><div><b>{run.requested_symbols?.join(', ') || 'Forex portfolio'}</b><small>{run.start_date} → {run.end_date} · {run.timeframe} · {run.trade_count} trades</small></div><strong className={run.net_pnl >= 0 ? 'positive' : 'negative'}>{run.risk_controls_enabled ? `${fmt(run.net_pnl, 2)} units` : money(run.net_pnl)}</strong><span>{new Date(run.created_at).toLocaleString()}</span></div>) : <Empty title="No historical paper runs yet" detail="Your first completed simulation will appear here." />}</section>
      {!currentCoverage.length && <div className="nx-empty-action"><p>Need sample bars to check the interface? The bundled sample data is synthetic and must never be treated as real historical performance.</p><button className="nx-secondary" onClick={() => void loadDemo()} disabled={busy}>Load synthetic sample data</button></div>}
    </>
  )

  const renderLivePaper = () => <>
    <PageHeading eyebrow="LIVE PAPER ENVIRONMENT" title="Live paper trading" subtitle="Connect the local MT5 quote bridge, record fresh broker ticks, and simulate fills against the active broker's bid/ask. No real broker orders are sent." />
    <div className="nx-callout"><Icon name="shield" /><div><b>Recorded-quote simulation only</b><span>Connect MT5, start the continuous tick recorder and wait for a fresh valid quote. The paper simulator reads the same active provider/broker stream. A disconnected or stale feed blocks new fills. Live broker execution remains disabled.</span></div></div>
    <LiveMarketPanel />
    <LiveFeedHealthPanel />
    <LiveMicrostructurePanel />
    <LiveRecorderPanel />
    <LivePaperPanel />
    <LiveIntelligencePanel />
  </>

  const renderLiveReal = () => <>
    <PageHeading eyebrow="LIVE EXECUTION ENVIRONMENT" title="Real trading" subtitle="This environment is intentionally locked. Selecting it never sends an order." />
    <div className="nx-mode-lock locked"><div className="nx-lock-icon"><Icon name="shield" /></div><div><span className="nx-eyebrow">EXECUTION LOCKED</span><h2>No real broker connection or order route exists</h2><p>Live execution requires an eligible broker and venue, verified instrument contract specifications, secure local credentials, complete risk limits, order-state reconciliation and an explicit activation procedure. None of these are enabled by this dashboard release.</p><div className="nx-inline-stats"><span><b>Order route</b><Status value="DISABLED" /></span><span><b>Credential storage</b><Status value="NOT_CONFIGURED" /></span><span><b>Risk governor</b><Status value="PROTOTYPE" /></span></div></div></div>
  </>

  const renderPage = () => {
    if (page === 'Automation Center') return <><PageHeading eyebrow="BUILDS 3.8–4.3 / AUTOMATION PLATFORM" title="Automation Center" subtitle="Explainable strategy council, global paper controls, detailed historical replay, explicitly armed Live-Paper automation and evidence reporting." /><AutomationCenterPanel mode={mode} /></>
    if (page === 'Trading Cockpit') return <><PageHeading eyebrow="BUILDS 3.6–3.7 / OPPORTUNITY WORKSPACE" title="Trading cockpit" subtitle="One mode-aware workspace for archived candles, broker-scoped live-paper data, research context and the simulated execution ledger." /><><OpportunityJournalPanel mode={mode} /><TradingCockpit mode={mode} /></></>
    if (page === 'Overview') {
      if (mode === 'HISTORICAL_PAPER') return renderHistoricalPaper()
      if (mode === 'LIVE_PAPER') return renderLivePaper()
      return renderLiveReal()
    }
    if (page === 'Research Protocol') return <><PageHeading eyebrow="FIVE-YEAR VALIDATION CONTROL" title="Research protocol" subtitle="Verify provider setup, define the 2-year development / year-3-onward locked out-of-sample split, and inspect live multi-timeframe confluence." /><ResearchProtocolPanel /></>
    if (page === 'Algorithm Engine') return <><PageHeading eyebrow="BUILDS 5.2–5.4 / UNIFIED RESEARCH ENGINE" title="Algorithm engine" subtitle="Versioned LONG / SHORT / WAIT decisions, point-in-time bid/ask replay and a shared simulated paper lifecycle. No historical downloads or real execution." /><AlgorithmEnginePanel /></>
    if (page === 'Data Hub') return <><PageHeading eyebrow="DATA ARCHIVE" title="Data Hub" subtitle="Inspect stored datasets, source provenance, quality checks and safe timeframe derivation." /><DataHub /></>
    if (page === 'Intelligence') return <><PageHeading eyebrow="READ-ONLY INTELLIGENCE OBSERVATORY" title="Intelligence" subtitle="Inspect the hierarchy, implementation state and actual recorded runtime traces. This area is observational; agents cannot be manually forced to trade from here." /><div className="nx-intel-summary"><Metric label="Registered modules" value={data.agents?.length || 0} /><Metric label="Implemented" value={(data.agents || []).filter((agent: Agent) => agent.status === 'IMPLEMENTED').length} /><Metric label="Partial / research" value={(data.agents || []).filter((agent: Agent) => ['PARTIAL', 'RESEARCH_ONLY'].includes(agent.status)).length} /><Metric label="Latest runtime records" value={data.agentRuns?.length || 0} /></div><div className="nx-panel"><div className="nx-panel-title"><div><span className="nx-eyebrow">AGENT HIERARCHY</span><h2>Intelligence modules</h2></div><span className="nx-muted">Read-only</span></div><div className="nx-agent-list">{(data.agents || []).map((agent: Agent) => <div className={`nx-agent ${agent.parent ? 'child' : 'root'}`} key={agent.id}><div className="nx-agent-marker"><Icon name="brain" /></div><div className="nx-agent-copy"><b>{agent.name}</b><small>{agent.description}</small><code>{agent.id}</code></div><Status value={agent.status} /></div>)}</div></div><div className="nx-panel"><div className="nx-panel-title"><div><span className="nx-eyebrow">RECENT EXECUTION</span><h2>What the modules actually did</h2></div><span className="nx-muted">Most recent 30 traces</span></div>{(data.agentRuns || []).slice(0, 30).map((run: any) => <div className="nx-run-row" key={run.run_id}><div><b>{run.agent_id}</b><small>{run.error || (typeof run.output === 'string' ? run.output : JSON.stringify(run.output || {}))}</small><code>{run.run_id}</code></div><Status value={run.status} /></div>)}{!data.agentRuns?.length && <Empty title="No runtime trace recorded" detail="A scan must be run before there are agent executions to inspect." />}</div></>
    if (page === 'Market Monitor') return <><PageHeading eyebrow="FOREX PAIR COVERAGE" title="Forex market monitor" subtitle="Seven configured major pairs. Archived data is shown separately from any connected live broker feed." /><div className="nx-toolbar"><label>Inspect symbol<select value={selectedSymbol} onChange={event => setSelectedSymbol(event.target.value)}>{(data.instruments || []).map((instrument: any) => <option key={instrument.symbol}>{instrument.symbol}</option>)}</select></label><label>Timeframe<select value={selectedTimeframe} onChange={event => setSelectedTimeframe(event.target.value)}>{['1m', '5m', '15m', '1h', '4h', '1d'].map(value => <option key={value}>{value}</option>)}</select></label></div><div className="nx-panel nx-table-wrap"><table><thead><tr><th>Symbol</th><th>Timeframe</th><th>Bars</th><th>First bar</th><th>Last bar</th><th>Source status</th></tr></thead><tbody>{(data.coverage || []).map((item: any) => <tr key={`${item.symbol}-${item.timeframe}`}><td><b>{item.symbol}</b></td><td>{item.timeframe}</td><td>{fmt(item.count, 0)}</td><td>{datePart(item.first_timestamp)}</td><td>{datePart(item.last_timestamp)}</td><td><Status value="ARCHIVED" /></td></tr>)}</tbody></table>{!data.coverage?.length && <Empty title="No market data archived" detail="Import a validated CSV in Data Hub to populate the archive." />}</div></>
    if (page === 'Decision Flow') return <><PageHeading eyebrow="AUDIT TRAIL" title="Decision flow" subtitle="Recorded decisions, including rejected opportunities and valid no-trade outcomes." /><div className="nx-panel">{(data.decisions || []).slice(0, 50).map((item: any) => <div className="nx-decision-row" key={item.decision_id}><div><b>{String(item.action || 'DECISION').replaceAll('_', ' ')}</b><small>{item.reason}</small><code>{item.trace_id}</code></div><time>{item.created_at ? new Date(item.created_at).toLocaleString() : ''}</time></div>)}{!data.decisions?.length && <Empty title="No decisions yet" detail="Run a market scan after importing usable data." />}</div></>
    if (page === 'Opportunity Board') return <><PageHeading eyebrow="CANDIDATE COMPETITION" title="Opportunity board" subtitle="Research candidates are not live orders. The risk checks remain the authority for any future paper execution." /><div className="nx-panel nx-table-wrap"><table><thead><tr><th>Symbol</th><th>Strategy</th><th>Side</th><th>Net edge (bps)</th><th>Confidence</th><th>Status</th><th>Reason</th></tr></thead><tbody>{(data.opportunities || []).slice(0, 80).map((item: any) => <tr key={item.candidate_id}><td><b>{item.symbol}</b><small>{item.timeframe}</small></td><td>{item.strategy_id}</td><td>{item.direction}</td><td>{fmt(item.expected_net_bps)}</td><td>{fmt(item.confidence * 100, 1)}%</td><td><Status value={item.status} /></td><td>{item.rejection_reason || '—'}</td></tr>)}</tbody></table>{!data.opportunities?.length && <Empty title="No candidates available" detail="Import history and run a market scan first." />}</div></>
    if (page === 'Portfolio & Risk') return <><PageHeading eyebrow="SIMULATED LEDGER" title="Portfolio & risk" subtitle="The current ledger is a simplified research simulator, not a broker account or a production risk engine." /><div className="nx-intel-summary"><Metric label="Open simulated positions" value={(data.paper?.positions || []).filter((item: any) => item.status === 'OPEN').length} /><Metric label="Closed positions" value={(data.paper?.positions || []).filter((item: any) => item.status === 'CLOSED').length} /><Metric label="Live order route" value="Disabled" /><Metric label="Risk model" value="Prototype" /></div><div className="nx-panel nx-table-wrap"><table><thead><tr><th>Symbol</th><th>Side</th><th>Quantity</th><th>Status</th><th>Opened</th><th>Realised P&L</th></tr></thead><tbody>{(data.paper?.positions || []).map((item: any) => <tr key={item.position_id}><td>{item.symbol}</td><td>{item.side}</td><td>{fmt(item.quantity)}</td><td><Status value={item.status} /></td><td>{item.opened_at ? new Date(item.opened_at).toLocaleString() : ''}</td><td>{item.realised_pnl == null ? '—' : money(item.realised_pnl)}</td></tr>)}</tbody></table>{!data.paper?.positions?.length && <Empty title="No paper positions" detail="The existing candidate-paper endpoint can create simplified simulated positions." />}</div></>
    if (page === 'News & Events') return <><PageHeading eyebrow="EVENT MEMORY" title="News & events" subtitle="The archive currently stores manually entered events and observations. No external news feed is connected." /><div className="nx-panel">{(data.events || []).slice(0, 50).map((item: any) => <div className="nx-event-row" key={item.id}><div><Status value={item.event_type} /><b>{item.payload?.title || item.event_type}</b><p>{item.payload?.content || ''}</p><small>{item.source} · {item.symbol || 'GLOBAL'}</small></div><time>{item.event_time ? new Date(item.event_time).toLocaleString() : ''}</time></div>)}{!data.events?.length && <Empty title="No events archived" detail="News provider adapters will be added after data-provider selection." />}</div></>
    if (page === 'Research Lab') return <><PageHeading eyebrow="ISOLATED RESEARCH" title="Research laboratory" subtitle="Track hypotheses and registered model metadata. Model training and automatic promotion are not enabled." /><div className="nx-panel">{(data.experiments || []).map((item: any) => <div className="nx-decision-row" key={item.experiment_id}><div><b>{item.name}</b><small>{item.hypothesis}</small></div><Status value={item.status} /></div>)}{!data.experiments?.length && <Empty title="No hypotheses recorded" detail="The experiment registry is empty." />}</div></>
    return <><PageHeading eyebrow="SYSTEM TELEMETRY" title="System health" subtitle="Local process and archive status. A healthy API does not mean market feeds are connected." /><div className="nx-intel-summary"><Metric label="API process" value={data.metrics?.pid ? 'Running' : 'Unknown'} /><Metric label="Free disk" value={data.metrics?.disk_free_bytes ? `${fmt(data.metrics.disk_free_bytes / 1024 / 1024 / 1024, 1)} GB` : '—'} /><Metric label="GPU required" value={data.metrics?.gpu_required ? 'Yes' : 'No'} /><Metric label="Live execution" value="Disabled" /></div><div className="nx-panel"><div className="nx-panel-title"><h2>Recovery metadata</h2><Status value={data.recovery?.provider_gap_fill_status || 'NO_PROVIDER'} /></div><pre className="nx-json">{JSON.stringify(data.recovery || {}, null, 2)}</pre></div></>
  }

  const activeMode = modeOptions.find(option => option.value === mode)!
  const navGroups = [...new Set(navigation.map(item => item.group))]

  return <div className="nx-app">
    <header className="nx-topbar">
      <div className="nx-brand-area">
        <button className="nx-menu-button" onClick={() => setMenuOpen(true)} aria-label="Open navigation menu"><Icon name="menu" /></button>
        <div className="nx-brand-mark">N</div>
        <div className="nx-brand-copy"><b>NEXORA</b><small>MARKET INTELLIGENCE</small></div>
      </div>
      <div className="nx-mode-switch" role="group" aria-label="Execution mode">{modeOptions.map(option => <button key={option.value} className={mode === option.value ? `active ${option.value.toLowerCase().replaceAll('_', '-')}` : ''} onClick={() => chooseMode(option.value)} title={option.description}>{option.label}</button>)}</div>
      <div className="nx-top-actions"><span className="nx-current-mode"><i />{activeMode.short}</span><button className="nx-icon-button" onClick={() => void refresh()} title="Refresh dashboard" aria-label="Refresh dashboard"><Icon name="refresh" /></button><button className="nx-logout" onClick={() => notify('Authentication is not enabled in this local build. No session was changed.')}>Logout <Icon name="logout" /></button></div>
    </header>

    <main className="nx-main">
      <div className="nx-context-row"><div><span className="nx-eyebrow">{activeMode.short} ENVIRONMENT</span><b>{page === 'Overview' && mode === 'HISTORICAL_PAPER' ? 'Historical simulation workspace' : page}</b></div><span className={`nx-mode-description ${mode.toLowerCase().replaceAll('_', '-')}`}>{activeMode.description}</span></div>
      {error && <div className="nx-error"><span>{error}</span><button onClick={() => setError('')} aria-label="Dismiss error"><Icon name="close" /></button></div>}
      {toast && <div className="nx-toast">{toast}</div>}
      {renderPage()}
    </main>
    <footer className="nx-footer"><span>NEXORA · LOCAL RESEARCH CONTROL ROOM</span><span>REAL ORDERS DISABLED · DATA SOURCE PROVENANCE REQUIRED</span></footer>

    {menuOpen && <div className="nx-menu-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) setMenuOpen(false) }}>
      <section className="nx-menu-dialog" role="dialog" aria-modal="true" aria-labelledby="nx-menu-title">
        <div className="nx-menu-head"><div><span className="nx-eyebrow">NEXORA WORKSPACES</span><h2 id="nx-menu-title">Navigation</h2></div><button className="nx-icon-button" onClick={() => setMenuOpen(false)} aria-label="Close menu"><Icon name="close" /></button></div>
        {navGroups.map(group => <div className="nx-menu-group" key={group}><span>{group}</span><div className="nx-menu-grid">{navigation.filter(item => item.group === group).map(item => <button key={item.page} className={page === item.page ? 'selected' : ''} onClick={() => selectPage(item.page)}><b>{item.page}</b><small>{item.description}</small><Icon name="arrow" /></button>)}</div></div>)}
        <div className="nx-menu-foot"><span>Execution mode is selected from the top bar.</span><button className="nx-secondary" onClick={() => { setMode('HISTORICAL_PAPER'); setPage('Overview'); setMenuOpen(false) }}>Open Historical Paper</button></div>
      </section>
    </div>}
  </div>
}

export default App
