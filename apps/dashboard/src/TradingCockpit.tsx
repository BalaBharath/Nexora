import { useCallback, useEffect, useMemo, useState, type ChangeEvent } from 'react'
import { api, post } from './api'
import './trading-cockpit.css'

type Mode = 'LIVE_REAL' | 'LIVE_PAPER' | 'HISTORICAL_PAPER'
type Timeframe = '1m' | '5m' | '15m' | '1h' | '4h' | '1d'
type Bar = {
  id: string
  time: string
  open: number
  high: number
  low: number
  close: number
  source: string
  quality: string
  providerId?: string
  brokerLabel?: string
  tickCount?: number
  revision?: number
}
type Snapshot = {
  connected?: boolean
  provider_id?: string
  broker_label?: string | null
  latest_quotes?: Array<Record<string, any>>
}
type Position = Record<string, any>
type Candidate = Record<string, any>

const SYMBOLS = ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD']
const ALL_TIMEFRAMES: Timeframe[] = ['1m', '5m', '15m', '1h', '4h', '1d']
const LIVE_TIMEFRAMES: Timeframe[] = ['1m', '5m', '15m', '1h']
const PLOT = { left: 72, right: 22, top: 22, bottom: 42, width: 1000, height: 420 }

const number = (value: unknown, digits = 2) => typeof value === 'number' && Number.isFinite(value)
  ? value.toLocaleString(undefined, { maximumFractionDigits: digits })
  : '—'
const priceDigits = (symbol: string) => symbol.endsWith('JPY') ? 3 : 5
const price = (value: unknown, symbol: string) => number(value, priceDigits(symbol))
const timeLabel = (value: string) => {
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString(undefined, { month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
const shortTime = (value: string) => {
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? '' : parsed.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

function normalizeBar(row: Record<string, any>, live: boolean): Bar | null {
  const open = Number(row.open)
  const high = Number(row.high)
  const low = Number(row.low)
  const close = Number(row.close)
  if (![open, high, low, close].every(value => Number.isFinite(value) && value > 0)) return null
  if (high < Math.max(open, close, low) || low > Math.min(open, close, high)) return null
  const time = String(row.bar_open_time || row.timestamp || (row.bar_open_ms ? new Date(Number(row.bar_open_ms)).toISOString() : ''))
  if (!time) return null
  return {
    id: String(row.bar_id || row.timestamp || row.bar_open_ms || time), time,
    open, high, low, close,
    source: live ? `${row.provider_id || 'MT5'} · ${row.broker_label || 'broker'}` : String(row.source || 'local archive'),
    quality: String(row.quality || 'RECORDED'),
    providerId: row.provider_id,
    brokerLabel: row.broker_label,
    tickCount: Number.isFinite(Number(row.tick_count)) ? Number(row.tick_count) : undefined,
    revision: Number.isFinite(Number(row.revision)) ? Number(row.revision) : undefined,
  }
}

function ema(values: number[], period: number): Array<number | null> {
  if (!values.length) return []
  const alpha = 2 / (period + 1)
  let current = values[0]
  return values.map((value, index) => {
    current = index === 0 ? value : alpha * value + (1 - alpha) * current
    return index + 1 >= period ? current : null
  })
}

function rsi(values: number[], period = 14): number | null {
  if (values.length <= period) return null
  let gains = 0
  let losses = 0
  for (let index = values.length - period; index < values.length; index += 1) {
    const change = values[index] - values[index - 1]
    gains += Math.max(0, change)
    losses += Math.max(0, -change)
  }
  if (losses === 0) return gains > 0 ? 100 : 50
  const relativeStrength = gains / losses
  return 100 - 100 / (1 + relativeStrength)
}

function Status({ value }: { value: string }) {
  return <span className={`tc-status ${value.toLowerCase().replaceAll('_', '-')}`}>{value.replaceAll('_', ' ')}</span>
}

function CandlestickChart({ bars, symbol, positions }: { bars: Bar[]; symbol: string; positions: Position[] }) {
  const visible = bars.slice(-110)
  const closes = visible.map(bar => bar.close)
  const fast = ema(closes, 20)
  const slow = ema(closes, 50)
  const geometry = useMemo(() => {
    if (!visible.length) return null
    const rawHigh = Math.max(...visible.map(bar => bar.high))
    const rawLow = Math.min(...visible.map(bar => bar.low))
    const padding = Math.max((rawHigh - rawLow) * 0.08, rawHigh * 0.00001)
    const high = rawHigh + padding
    const low = Math.max(Number.EPSILON, rawLow - padding)
    const plotWidth = PLOT.width - PLOT.left - PLOT.right
    const plotHeight = PLOT.height - PLOT.top - PLOT.bottom
    const x = (index: number) => PLOT.left + (index + 0.5) * (plotWidth / visible.length)
    const y = (value: number) => PLOT.top + (high - value) / (high - low) * plotHeight
    return { high, low, x, y, plotWidth, plotHeight, candleWidth: Math.max(3, Math.min(13, plotWidth / visible.length * 0.64)) }
  }, [visible])

  if (!geometry) return <div className="tc-chart-empty"><b>No candles available</b><span>Choose another pair/timeframe or import/build bars for this data source.</span></div>

  const line = (values: Array<number | null>) => values
    .map((value, index) => value == null ? null : `${geometry.x(index)},${geometry.y(value)}`)
    .filter((value): value is string => value !== null)
    .join(' ')
  const grid = Array.from({ length: 5 }, (_, index) => geometry.high - (geometry.high - geometry.low) * index / 4)

  return <div className="tc-chart-wrap">
    <svg className="tc-chart" viewBox={`0 0 ${PLOT.width} ${PLOT.height}`} role="img" aria-label={`${symbol} candlestick chart`}>
      {grid.map((value, index) => <g key={`grid-${index}`}>
        <line x1={PLOT.left} x2={PLOT.width - PLOT.right} y1={geometry.y(value)} y2={geometry.y(value)} className="tc-grid-line" />
        <text x={PLOT.left - 10} y={geometry.y(value) + 4} textAnchor="end" className="tc-axis-label">{price(value, symbol)}</text>
      </g>)}
      {visible.map((bar, index) => {
        const x = geometry.x(index)
        const rising = bar.close >= bar.open
        const bodyTop = geometry.y(Math.max(bar.open, bar.close))
        const bodyBottom = geometry.y(Math.min(bar.open, bar.close))
        const bodyHeight = Math.max(1.5, bodyBottom - bodyTop)
        return <g key={bar.id} className={rising ? 'tc-candle-up' : 'tc-candle-down'}>
          <line x1={x} x2={x} y1={geometry.y(bar.high)} y2={geometry.y(bar.low)} className="tc-wick" />
          <rect x={x - geometry.candleWidth / 2} y={bodyTop} width={geometry.candleWidth} height={bodyHeight} rx="0.7" className="tc-candle-body">
            <title>{`${timeLabel(bar.time)} · O ${price(bar.open, symbol)} · H ${price(bar.high, symbol)} · L ${price(bar.low, symbol)} · C ${price(bar.close, symbol)}`}</title>
          </rect>
        </g>
      })}
      <polyline points={line(fast)} className="tc-ema-fast" />
      <polyline points={line(slow)} className="tc-ema-slow" />
      {positions.map(position => {
        const entry = Number(position.entry_price)
        if (!Number.isFinite(entry) || entry < geometry.low || entry > geometry.high) return null
        const y = geometry.y(entry)
        return <g key={String(position.position_id)}>
          <line x1={PLOT.left} x2={PLOT.width - PLOT.right} y1={y} y2={y} className={position.side === 'LONG' ? 'tc-entry-long' : 'tc-entry-short'} />
          <text x={PLOT.width - PLOT.right - 6} y={y - 5} textAnchor="end" className="tc-entry-label">{position.side} ENTRY</text>
        </g>
      })}
      {[0, Math.floor((visible.length - 1) / 3), Math.floor((visible.length - 1) * 2 / 3), visible.length - 1]
        .filter((index, position, list) => list.indexOf(index) === position)
        .map(index => <text key={`time-${index}`} x={geometry.x(index)} y={PLOT.height - 13} textAnchor="middle" className="tc-axis-label">{shortTime(visible[index].time)}</text>)}
    </svg>
    <div className="tc-chart-legend"><span><i className="up" /> Up candle</span><span><i className="down" /> Down candle</span><span><i className="ema-fast" /> EMA 20</span><span><i className="ema-slow" /> EMA 50</span>{positions.length > 0 && <span><i className="entry" /> Open paper entry</span>}</div>
  </div>
}

export default function TradingCockpit({ mode }: { mode: Mode }) {
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState<Timeframe>('1h')
  const [bars, setBars] = useState<Bar[]>([])
  const [feed, setFeed] = useState<Snapshot | null>(null)
  const [paper, setPaper] = useState<{ positions: Position[]; orders: Position[]; fills: Position[] }>({ positions: [], orders: [], fills: [] })
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [historicalRuns, setHistoricalRuns] = useState<Position[]>([])
  const [activeTab, setActiveTab] = useState<'POSITIONS' | 'ORDERS' | 'FILLS'>('POSITIONS')
  const [loading, setLoading] = useState(false)
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [lastUpdated, setLastUpdated] = useState('')

  const supportedTimeframes = mode === 'LIVE_PAPER' ? LIVE_TIMEFRAMES : ALL_TIMEFRAMES
  const scopedPositions = useMemo(() => paper.positions.filter(position =>
    position.symbol === symbol && position.status === 'OPEN' &&
    (mode !== 'LIVE_PAPER' || (position.provider_id === feed?.provider_id && position.broker_label === feed?.broker_label))),
  [paper.positions, symbol, mode, feed])
  const latestBar = bars[bars.length - 1]
  const closes = bars.map(bar => bar.close)
  const ema20Values = ema(closes, 20)
  const ema50Values = ema(closes, 50)
  const latestEma20 = ema20Values.length ? ema20Values[ema20Values.length - 1] : null
  const latestEma50 = ema50Values.length ? ema50Values[ema50Values.length - 1] : null
  const latestRsi = rsi(closes)
  const liveQuote = feed?.latest_quotes?.find(item => item.symbol === symbol && item.broker_label === feed?.broker_label)
  const selectedCandidate = candidates.filter(candidate => candidate.symbol === symbol)
  const activeRows = activeTab === 'POSITIONS'
    ? paper.positions.filter(item => item.symbol === symbol && (mode !== 'LIVE_PAPER' || (item.provider_id === feed?.provider_id && item.broker_label === feed?.broker_label)))
    : activeTab === 'ORDERS'
      ? paper.orders.filter(item => item.symbol === symbol && (mode !== 'LIVE_PAPER' || (item.provider_id === feed?.provider_id && item.broker_label === feed?.broker_label)))
      : paper.fills.filter(item => item.symbol === symbol && (mode !== 'LIVE_PAPER' || (item.provider_id === feed?.provider_id && item.broker_label === feed?.broker_label)))

  const refresh = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    setError('')
    setMessage('')
    try {
      if (mode === 'LIVE_PAPER') {
        const status = await api<Snapshot>('/live-market/status')
        setFeed(status)
        if (!status.connected || !status.broker_label) {
          setBars([])
          setPaper({ positions: [], orders: [], fills: [] })
          setCandidates([])
          setMessage('MT5 is not connected. Connect the intended broker and record valid ticks before viewing a live-paper chart.')
          setLastUpdated(new Date().toISOString())
          return
        }
        const query = new URLSearchParams({ symbol, timeframe, limit: '250' })
        const barResponse = await api<{ items: Array<Record<string, any>> }>(`/live-market/bars?${query.toString()}`)
        const sourceRows = (barResponse.items || []).filter(row =>
          row.provider_id === status.provider_id && row.broker_label === status.broker_label)
        const normalized = sourceRows.map(row => normalizeBar(row, true)).filter((row): row is Bar => row !== null).reverse()
        setBars(normalized)
        const [paperResult, intelligenceResult] = await Promise.allSettled([
          api<{ positions: Position[]; orders: Position[]; fills: Position[] }>('/live-market/paper/state?limit=100'),
          api<{ items: Array<{ symbol: string; candidates: Candidate[] }> }>(`/live-market/intelligence/snapshot?timeframe=${timeframe}`),
        ])
        if (paperResult.status === 'fulfilled') setPaper(paperResult.value)
        else setPaper({ positions: [], orders: [], fills: [] })
        if (intelligenceResult.status === 'fulfilled') {
          const item = intelligenceResult.value.items?.find(row => row.symbol === symbol)
          setCandidates(item?.candidates || [])
        } else setCandidates([])
        if (!normalized.length) setMessage('No completed bars exist for this broker/pair/timeframe yet. Start the tick recorder, collect ticks, then build completed bars.')
      } else {
        const query = new URLSearchParams({ symbol, timeframe, limit: '250' })
        const result = await api<{ bars: Array<Record<string, any>> }>(`/market/bars?${query.toString()}`)
        setBars((result.bars || []).map(row => normalizeBar(row, false)).filter((row): row is Bar => row !== null))
        setFeed(null)
        setPaper({ positions: [], orders: [], fills: [] })
        setCandidates([])
        if (mode === 'HISTORICAL_PAPER') {
          const runs = await api<{ items: Position[] }>('/historical-paper/runs?limit=6')
          setHistoricalRuns(runs.items || [])
        }
        if (!result.bars?.length) setMessage('No archived OHLC bars are stored for this pair/timeframe. Import valid CSV data in Data Hub first.')
        if (mode === 'LIVE_REAL') setMessage('Real execution is locked. The candles shown here are archived reference data only, not a live broker feed.')
      }
      setLastUpdated(new Date().toISOString())
    } catch (reason) {
      setError((reason as Error).message || 'Unable to load cockpit data')
      setLastUpdated(new Date().toISOString())
    } finally {
      if (!silent) setLoading(false)
    }
  }, [mode, symbol, timeframe])

  useEffect(() => {
    void refresh()
    if (mode !== 'LIVE_PAPER') return
    const timer = window.setInterval(() => void refresh(true), 15000)
    return () => window.clearInterval(timer)
  }, [refresh, mode])

  useEffect(() => {
    if (!supportedTimeframes.includes(timeframe)) setTimeframe('1h')
  }, [supportedTimeframes, timeframe])

  const buildBars = async () => {
    if (mode !== 'LIVE_PAPER' || !feed?.connected) return
    setBuilding(true)
    setError('')
    setMessage('')
    try {
      const result = await post('/live-market/bars/build', { timeframe, lookback_minutes: 1440 })
      await refresh(true)
      setMessage(`Completed-bar build finished: ${result.inserted_bars ?? 0} new, ${result.revised_bars ?? 0} revised, ${result.unchanged_bars ?? 0} unchanged.`)
    } catch (reason) {
      setError((reason as Error).message || 'Unable to build bars from recorded ticks')
    } finally {
      setBuilding(false)
    }
  }

  const modeLabel = mode === 'LIVE_PAPER' ? 'LIVE PAPER · ACTIVE BROKER' : mode === 'HISTORICAL_PAPER' ? 'HISTORICAL PAPER · ARCHIVE' : 'LIVE REAL · LOCKED'
  const sourceLabel = mode === 'LIVE_PAPER'
    ? feed?.connected ? `${feed.broker_label} · ${feed.provider_id}` : 'No connected MT5 source'
    : latestBar?.source || 'No archived source'
  const tableRows = activeRows.slice(0, 8)

  return <section className="tc-root">
    {mode === 'LIVE_REAL' && <div className="tc-banner locked"><b>REAL EXECUTION LOCKED</b><span>No real broker order route or account connection exists. Archived candles below are reference data only.</span></div>}
    {mode === 'HISTORICAL_PAPER' && <div className="tc-banner archive"><b>HISTORICAL RESEARCH VIEW</b><span>Chart reads the same local OHLC archive used by the existing Historical Paper runner. It does not imply point-in-time completeness or broker fills.</span></div>}
    {mode === 'LIVE_PAPER' && <div className="tc-banner live"><b>LIVE-PAPER DATA ONLY</b><span>Bars and paper records are filtered to the currently connected MT5 broker/provider. Research candidates are observational and are not routed to orders.</span></div>}

    <div className="tc-toolbar">
      <div className="tc-selectors">
        <label>Forex pair<select value={symbol} onChange={(event: ChangeEvent<HTMLSelectElement>) => setSymbol(event.target.value)}>{SYMBOLS.map(item => <option key={item}>{item}</option>)}</select></label>
        <label>Timeframe<select value={timeframe} onChange={(event: ChangeEvent<HTMLSelectElement>) => setTimeframe(event.target.value as Timeframe)}>{supportedTimeframes.map(item => <option key={item}>{item}</option>)}</select></label>
      </div>
      <div className="tc-actions">
        {mode === 'LIVE_PAPER' && <button className="tc-secondary" onClick={() => void buildBars()} disabled={building || !feed?.connected}>{building ? 'Building bars…' : 'Build 24h bars · all pairs'}</button>}
        <button className="tc-primary" onClick={() => void refresh()} disabled={loading}>{loading ? 'Refreshing…' : 'Refresh chart'}</button>
      </div>
    </div>

    {error && <div className="tc-message error">{error}</div>}
    {message && <div className="tc-message info">{message}</div>}

    <div className="tc-market-strip">
      <div><span>Selected market</span><b>{symbol}</b><small>{timeframe} · {modeLabel}</small></div>
      <div><span>Last close</span><b>{latestBar ? price(latestBar.close, symbol) : '—'}</b><small>{latestBar ? timeLabel(latestBar.time) : 'No bar'}</small></div>
      <div><span>EMA 20 / 50</span><b>{latestEma20 == null ? '—' : price(latestEma20, symbol)} / {latestEma50 == null ? '—' : price(latestEma50, symbol)}</b><small>Calculated from displayed bars</small></div>
      <div><span>RSI 14</span><b>{latestRsi == null ? '—' : number(latestRsi, 1)}</b><small>Simple rolling gain/loss estimate</small></div>
      <div><span>Bars loaded</span><b>{bars.length.toLocaleString()}</b><small>{lastUpdated ? `Updated ${new Date(lastUpdated).toLocaleTimeString()}` : 'Not refreshed'}</small></div>
    </div>

    <div className="tc-chart-panel">
      <div className="tc-panel-head">
        <div><span className="tc-eyebrow">PRICE ACTION · CANDLESTICKS</span><h2>{symbol} <small>{timeframe}</small></h2><p>{sourceLabel}</p></div>
        <div className="tc-source-state"><Status value={mode === 'LIVE_PAPER' ? (feed?.connected ? 'CONNECTED' : 'DISCONNECTED') : mode === 'LIVE_REAL' ? 'LOCKED' : 'ARCHIVED'} />
          {mode === 'LIVE_PAPER' && liveQuote && <small>Last saved snapshot: bid {price(liveQuote.bid, symbol)} · ask {price(liveQuote.ask, symbol)} · age-at-capture {number(liveQuote.age_seconds, 1)}s</small>}
          {latestBar && <small>Latest source quality: {latestBar.quality}{latestBar.tickCount != null ? ` · ${latestBar.tickCount} ticks` : ''}{latestBar.revision != null ? ` · rev ${latestBar.revision}` : ''}</small>}
        </div>
      </div>
      <CandlestickChart bars={bars} symbol={symbol} positions={scopedPositions} />
      <div className="tc-chart-foot"><span>{bars.length ? `${timeLabel(bars[0].time)} — ${timeLabel(bars[bars.length - 1].time)}` : 'No chart range'}</span><span>EMA overlays are visual indicators only; no trade signal is generated by the chart.</span></div>
    </div>

    <div className="tc-lower-grid">
      <section className="tc-card">
        <div className="tc-panel-head compact"><div><span className="tc-eyebrow">RESEARCH CONTEXT</span><h2>Regime & candidate signals</h2></div><Status value={mode === 'LIVE_PAPER' ? (selectedCandidate.length ? 'RESEARCH_ONLY' : 'OBSERVATIONAL') : mode === 'LIVE_REAL' ? 'LOCKED' : 'ARCHIVE_ONLY'} /></div>
        {mode === 'LIVE_PAPER' ? selectedCandidate.length ? selectedCandidate.map(candidate => <div className="tc-candidate" key={String(candidate.candidate_id)}>
          <div><b>{String(candidate.direction || '—')} · {String(candidate.strategy_id || 'Research strategy')}</b><small>{String(candidate.regime || '—')} · rule strength {number(candidate.signal_strength, 3)}</small></div>
          <p>{String(candidate.reason || 'No explanation returned.')}</p>
        </div>) : <div className="tc-empty"><b>No eligible candidate for {symbol}</b><span>Insufficient/stale completed bars or no current rule match. A no-candidate result is valid.</span></div>
          : mode === 'LIVE_REAL' ? <div className="tc-empty"><b>Real strategy routing is unavailable</b><span>No candidates from this view can be converted into real broker orders.</span></div>
            : <div className="tc-empty"><b>Historical chart is observational</b><span>Run Historical Paper from Overview to generate a replay result. Saved runs are listed below.</span></div>}
        {mode === 'LIVE_PAPER' && <p className="tc-footnote">Candidates come from the existing deterministic live-intelligence rules. They are not calibrated probabilities, recommendations or automatic orders.</p>}
        {mode === 'HISTORICAL_PAPER' && <div className="tc-run-list">{historicalRuns.slice(0, 5).map(run => <div className="tc-run" key={String(run.backtest_id)}><div><b>{String(run.timeframe || '—')} · {String(run.start_date || '')} → {String(run.end_date || '')}</b><small>{number(run.trade_count, 0)} trades · {String(run.created_at || '')}</small></div><strong>{number(run.net_pnl, 2)}{run.risk_controls_enabled ? ' units' : ''}</strong></div>)}{!historicalRuns.length && <small className="tc-muted">No saved Historical Paper runs yet.</small>}</div>}
      </section>

      <section className="tc-card">
        <div className="tc-panel-head compact"><div><span className="tc-eyebrow">SIMULATED EXECUTION LEDGER</span><h2>Positions · orders · fills</h2></div><span className="tc-readonly">READ ONLY</span></div>
        {mode === 'LIVE_PAPER' ? <>
          <div className="tc-tabs">{(['POSITIONS', 'ORDERS', 'FILLS'] as const).map(tab => <button key={tab} className={activeTab === tab ? 'active' : ''} onClick={() => setActiveTab(tab)}>{tab}</button>)}</div>
          <div className="tc-ledger-list">{tableRows.map((row, index) => <div className="tc-ledger-row" key={String(row.position_id || row.order_id || row.fill_id || index)}>
            <div><b>{String(row.side || row.fill_type || row.status || 'Record')}</b><small>{String(row.status || row.fill_type || '—')} · {String(row.created_at || row.opened_at || '—')}</small></div>
            <div><b>{row.quantity_units != null ? number(row.quantity_units, 0) : '—'}</b><small>{row.fill_price != null ? price(row.fill_price, symbol) : row.entry_price != null ? price(row.entry_price, symbol) : '—'}</small></div>
            <div><b className={Number(row.net_pnl) >= 0 ? 'tc-positive' : 'tc-negative'}>{row.net_pnl == null ? '—' : number(row.net_pnl, 2)}</b><small>{row.net_pnl == null ? 'P&L not realised' : 'Quote currency'}</small></div>
          </div>)}{!tableRows.length && <div className="tc-empty"><b>No {activeTab.toLowerCase()} for {symbol}</b><span>Paper records for other pairs or broker sources are not mixed into this view.</span></div>}</div>
          <p className="tc-footnote">The completed-bar build processes all configured pairs and recorded source streams for the selected timeframe; this chart then filters to the active broker and selected pair. This ledger is observational. Use the existing Live Paper workspace for explicitly requested paper actions. Nothing here submits, closes or modifies an order.</p>
        </> : mode === 'LIVE_REAL' ? <div className="tc-empty"><b>Real orders unavailable</b><span>Real broker account state and order lifecycle are not connected.</span></div>
          : <div className="tc-empty"><b>Historical run ledger is separate</b><span>This chart does not invent historical order/fill records. View trade statistics in the Historical Paper run result.</span></div>}
      </section>
    </div>
    <div className="tc-bottom-note"><b>Execution boundary</b><span>Build 3.5.0 is a read-only workspace. Live Paper data is scoped to the connected broker/provider; Historical Paper reads the local OHLC archive; Live Real remains locked. No new broker order API, account read, external data download or third-party package is added.</span></div>
  </section>
}
