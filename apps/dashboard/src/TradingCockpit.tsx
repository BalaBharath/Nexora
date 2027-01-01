/* NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, post } from './api'
import './trading-cockpit.css'

type Mode = 'LIVE_REAL' | 'LIVE_PAPER' | 'HISTORICAL_PAPER'
type Timeframe = '1m' | '5m' | '15m' | '30m' | '1h'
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
type Quote = {
  bid?: number
  ask?: number
  spread?: number
  age_seconds?: number
  event_time?: string
  quality_status?: string
}
type MarketItem = {
  symbol: string
  provider_id?: string | null
  broker_label?: string | null
  active_source_connected?: boolean
  data_state?: string
  block_reason?: string | null
  last_quote?: Quote | null
  last_bar_age_seconds?: number | null
  features?: Record<string, any>
  regime?: { regime?: string; rule_strength?: number | null; explanation?: string }
  candidates?: Candidate[]
}
type Candidate = Record<string, any>
type Feed = { connected?: boolean; provider_id?: string; broker_label?: string | null }
type PaperState = { positions: Position[]; orders: Position[]; fills: Position[] }
type Position = Record<string, any>
type Protection = Record<string, any>
type PairView = { symbol: string; bars: Bar[]; item?: MarketItem; candidate?: Candidate; score: number | null }

const PAIRS = ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD']
const TIMEFRAMES: Timeframe[] = ['1m', '5m', '15m', '30m', '1h']
const DIRECT_TIMEFRAMES: Exclude<Timeframe, '30m'>[] = ['1m', '5m', '15m', '1h']
const PERIOD_MS: Record<Timeframe, number> = { '1m': 60_000, '5m': 300_000, '15m': 900_000, '30m': 1_800_000, '1h': 3_600_000 }
const PLOT = { width: 800, height: 300, left: 62, right: 14, top: 16, bottom: 30 }

const finite = (value: unknown): number | null => {
  const parsed = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(parsed) ? parsed : null
}
const fmt = (value: unknown, digits = 2) => {
  const parsed = finite(value)
  return parsed == null ? '—' : parsed.toLocaleString(undefined, { maximumFractionDigits: digits })
}
const digitsFor = (symbol: string) => symbol.endsWith('JPY') ? 3 : 5
const px = (value: unknown, symbol: string) => fmt(value, digitsFor(symbol))
const parsedTime = (value: string) => {
  const result = Date.parse(value)
  return Number.isFinite(result) ? result : null
}
const timeText = (value?: string) => {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function normalizeBars(rows: Array<Record<string, any>>, live: boolean): Bar[] {
  return rows.map((row, index): Bar | null => {
    const open = finite(row.open)
    const high = finite(row.high)
    const low = finite(row.low)
    const close = finite(row.close)
    if ([open, high, low, close].some(value => value == null || value <= 0)) return null
    if (high! < Math.max(open!, close!, low!) || low! > Math.min(open!, close!, high!)) return null
    const time = String(row.bar_open_time || row.timestamp || (row.bar_open_ms ? new Date(Number(row.bar_open_ms)).toISOString() : ''))
    if (!time || parsedTime(time) == null) return null
    return {
      id: String(row.bar_id || row.timestamp || row.bar_open_ms || `${time}-${index}`),
      time, open: open!, high: high!, low: low!, close: close!,
      source: live ? `${row.provider_id || 'MT5'} · ${row.broker_label || 'broker'}` : String(row.source || 'local archive'),
      quality: String(row.quality || 'RECORDED'),
      providerId: row.provider_id,
      brokerLabel: row.broker_label,
      tickCount: finite(row.tick_count) ?? undefined,
      revision: finite(row.revision) ?? undefined,
    }
  }).filter((row): row is Bar => row !== null).sort((a, b) => (parsedTime(a.time) || 0) - (parsedTime(b.time) || 0))
}

function aggregateThirtyMinutes(source: Bar[]): Bar[] {
  const groups = new Map<number, Bar[]>()
  for (const bar of source) {
    const time = parsedTime(bar.time)
    if (time == null) continue
    const bucket = Math.floor(time / PERIOD_MS['30m']) * PERIOD_MS['30m']
    const group = groups.get(bucket) || []
    group.push(bar)
    groups.set(bucket, group)
  }
  const result: Bar[] = []
  for (const [bucket, group] of groups) {
    group.sort((a, b) => (parsedTime(a.time) || 0) - (parsedTime(b.time) || 0))
    // Only publish a derived 30m bar when all six constituent 5m bars exist.
    if (group.length !== 6) continue
    const expected = Array.from({ length: 6 }, (_, index) => bucket + index * PERIOD_MS['5m'])
    if (!expected.every((value, index) => parsedTime(group[index].time) === value)) continue
    result.push({
      id: `derived-30m-${bucket}`,
      time: new Date(bucket).toISOString(),
      open: group[0].open,
      high: Math.max(...group.map(bar => bar.high)),
      low: Math.min(...group.map(bar => bar.low)),
      close: group[group.length - 1].close,
      source: 'derived from six complete 5m bars',
      quality: 'DERIVED_COMPLETE',
    })
  }
  return result.sort((a, b) => (parsedTime(a.time) || 0) - (parsedTime(b.time) || 0))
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

function trendOf(bars: Bar[]): string {
  if (bars.length < 20) return 'Warming up'
  const closes = bars.map(bar => bar.close)
  const fastSeries = ema(closes, 20)
  const slowSeries = ema(closes, Math.min(50, closes.length))
  const fast = fastSeries[fastSeries.length - 1]
  const slow = slowSeries[slowSeries.length - 1]
  if (fast == null || slow == null) return 'Warming up'
  if (fast > slow * 1.00001) return 'Bullish bias'
  if (fast < slow * 0.99999) return 'Bearish bias'
  return 'Neutral'
}

function StatePill({ value }: { value: string }) {
  const state = value.toLowerCase().replaceAll('_', '-')
  return <span className={`tc36-pill ${state}`}>{value.replaceAll('_', ' ')}</span>
}

function MiniCandles({ bars, symbol }: { bars: Bar[]; symbol: string }) {
  const visible = bars.slice(-36)
  if (!visible.length) return <div className="tc36-mini-empty">No 1m bars</div>
  const high = Math.max(...visible.map(bar => bar.high))
  const low = Math.min(...visible.map(bar => bar.low))
  const range = Math.max(high - low, high * 0.00001)
  const xGap = 260 / visible.length
  const y = (value: number) => 42 - ((value - low) / range) * 36
  return <svg className="tc36-mini-chart" viewBox="0 0 270 52" role="img" aria-label={`${symbol} recent one-minute candles`}>
    {visible.map((bar, index) => {
      const x = 5 + index * xGap + xGap / 2
      const up = bar.close >= bar.open
      const bodyTop = Math.min(y(bar.open), y(bar.close))
      const bodyBottom = Math.max(y(bar.open), y(bar.close))
      return <g key={bar.id} className={up ? 'up' : 'down'}>
        <line x1={x} x2={x} y1={y(bar.high)} y2={y(bar.low)} />
        <rect x={x - Math.max(1.2, xGap * .27)} y={bodyTop} width={Math.max(2, xGap * .54)} height={Math.max(1.2, bodyBottom - bodyTop)} rx=".5" />
      </g>
    })}
  </svg>
}

function MultiTimeframeChart({
  bars, symbol, timeframe, positions, protections, fills, main = false,
}: {
  bars: Bar[]; symbol: string; timeframe: Timeframe; positions: Position[];
  protections: Protection[]; fills: Position[]; main?: boolean
}) {
  const visible = bars.slice(-72)
  if (!visible.length) return <section className={`tc36-chart-card ${main ? 'main' : ''}`}>
    <div className="tc36-chart-title"><b>{timeframe}</b><span>NO DATA</span></div>
    <div className="tc36-chart-empty">No complete {timeframe} candles in this source. Missing intervals are not fabricated.</div>
  </section>

  const rawHigh = Math.max(...visible.map(bar => bar.high))
  const rawLow = Math.min(...visible.map(bar => bar.low))
  const padding = Math.max((rawHigh - rawLow) * .12, rawHigh * .00002)
  const high = rawHigh + padding
  const low = Math.max(Number.EPSILON, rawLow - padding)
  const plotWidth = PLOT.width - PLOT.left - PLOT.right
  const plotHeight = PLOT.height - PLOT.top - PLOT.bottom
  const x = (index: number) => PLOT.left + (index + .5) * plotWidth / visible.length
  const y = (value: number) => PLOT.top + ((high - value) / (high - low)) * plotHeight
  const candleWidth = Math.max(2.4, Math.min(10, plotWidth / visible.length * .62))
  const closes = visible.map(bar => bar.close)
  const fast = ema(closes, 20)
  const slow = ema(closes, 50)
  const polyline = (values: Array<number | null>) => values.map((value, index) => value == null ? null : `${x(index)},${y(value)}`).filter((value): value is string => value !== null).join(' ')
  const protectionByPosition = new Map(protections.map(item => [String(item.position_id), item]))
  const fillMarkers = fills.flatMap(fill => {
    const time = parsedTime(String(fill.created_at || fill.quote_event_time || ''))
    const value = finite(fill.fill_price)
    if (time == null || value == null || value < low || value > high) return []
    if (time < (parsedTime(visible[0].time) || 0) || time > (parsedTime(visible[visible.length - 1].time) || 0) + PERIOD_MS[timeframe]) return []
    let nearest = 0
    let distance = Number.POSITIVE_INFINITY
    visible.forEach((bar, index) => {
      const diff = Math.abs((parsedTime(bar.time) || 0) - time)
      if (diff < distance) { nearest = index; distance = diff }
    })
    return [{ fill, x: x(nearest), y: y(value) }]
  })

  return <section className={`tc36-chart-card ${main ? 'main' : ''}`}>
    <div className="tc36-chart-title"><div><b>{timeframe}</b><small>{visible.length} candles · {trendOf(bars)}</small></div><span>{px(visible[visible.length - 1].close, symbol)}</span></div>
    <svg className="tc36-candle-chart" viewBox={`0 0 ${PLOT.width} ${PLOT.height}`} role="img" aria-label={`${symbol} ${timeframe} candlestick chart`}>
      {[0, 1, 2, 3].map(index => {
        const value = high - (high - low) * index / 3
        return <g key={index}><line x1={PLOT.left} x2={PLOT.width - PLOT.right} y1={y(value)} y2={y(value)} className="grid"/><text x={PLOT.left - 7} y={y(value) + 3} textAnchor="end" className="axis">{px(value, symbol)}</text></g>
      })}
      {visible.map((bar, index) => {
        const cx = x(index)
        const rising = bar.close >= bar.open
        const top = y(Math.max(bar.open, bar.close))
        const bottom = y(Math.min(bar.open, bar.close))
        return <g key={bar.id} className={rising ? 'candle-up' : 'candle-down'}>
          <line x1={cx} x2={cx} y1={y(bar.high)} y2={y(bar.low)} className="wick" />
          <rect x={cx - candleWidth / 2} y={top} width={candleWidth} height={Math.max(1.2, bottom - top)} className="body"><title>{`${timeText(bar.time)} O ${px(bar.open, symbol)} H ${px(bar.high, symbol)} L ${px(bar.low, symbol)} C ${px(bar.close, symbol)}`}</title></rect>
        </g>
      })}
      <polyline points={polyline(fast)} className="ema20" />
      <polyline points={polyline(slow)} className="ema50" />
      {positions.map(position => {
        const entry = finite(position.entry_price)
        const protection = protectionByPosition.get(String(position.position_id))
        const levels = [
          { value: entry, label: `${position.side} ENTRY`, kind: 'entry' },
          { value: finite(protection?.stop_loss_price), label: 'STOP LOSS', kind: 'stop' },
          { value: finite(protection?.take_profit_price), label: 'TAKE PROFIT', kind: 'target' },
        ]
        return levels.map(level => {
          if (level.value == null || level.value < low || level.value > high) return null
          const yy = y(level.value)
          return <g key={`${position.position_id}-${level.kind}`} className={`level ${level.kind}`}>
            <line x1={PLOT.left} x2={PLOT.width - PLOT.right} y1={yy} y2={yy} />
            <text x={PLOT.width - PLOT.right - 4} y={yy - 4} textAnchor="end">{level.label}</text>
          </g>
        })
      })}
      {fillMarkers.map(({ fill, x: markerX, y: markerY }, index) => <g key={String(fill.fill_id || index)} className={fill.fill_type === 'ENTRY' ? 'fill-entry' : 'fill-exit'}>
        <circle cx={markerX} cy={markerY} r="4"/><title>{`${fill.fill_type || 'FILL'} · ${px(fill.fill_price, symbol)} · ${timeText(fill.created_at)}`}</title>
      </g>)}
      {[0, Math.floor((visible.length - 1) / 2), visible.length - 1].filter((value, index, all) => all.indexOf(value) === index).map(index => <text key={index} x={x(index)} y={PLOT.height - 8} textAnchor="middle" className="axis">{new Date(visible[index].time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</text>)}
    </svg>
    <div className="tc36-chart-legend"><span><i className="l-up"/>Up</span><span><i className="l-down"/>Down</span><span><i className="l-ema20"/>EMA20</span><span><i className="l-ema50"/>EMA50</span><span><i className="l-entry"/>Entry</span><span><i className="l-stop"/>Stop</span><span><i className="l-target"/>Target</span><span><i className="l-fill"/>Fill</span></div>
  </section>
}

export default function TradingCockpit({ mode }: { mode: Mode }) {
  const [view, setView] = useState<'monitor' | 'desk'>('monitor')
  const [selectedSymbol, setSelectedSymbol] = useState('EURUSD')
  const [feed, setFeed] = useState<Feed | null>(null)
  const [intelligence, setIntelligence] = useState<MarketItem[]>([])
  const [overviewBars, setOverviewBars] = useState<Record<string, Bar[]>>({})
  const [leaderSymbol, setLeaderSymbol] = useState('')
  const [paper, setPaper] = useState<PaperState>({ positions: [], orders: [], fills: [] })
  const [protections, setProtections] = useState<Protection[]>([])
  const [chartBars, setChartBars] = useState<Partial<Record<Timeframe, Bar[]>>>({})
  const [overviewLoading, setOverviewLoading] = useState(false)
  const [deskLoading, setDeskLoading] = useState(false)
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [lastUpdated, setLastUpdated] = useState('')

  const refreshOverview = useCallback(async (silent = false) => {
    if (!silent) setOverviewLoading(true)
    setError('')
    try {
      let activeFeed: Feed | null = null
      let nextIntelligence: MarketItem[] = []
      let nextPaper: PaperState = { positions: [], orders: [], fills: [] }
      let nextProtections: Protection[] = []
      if (mode === 'LIVE_PAPER') {
        activeFeed = await api<Feed>('/live-market/status')
        setFeed(activeFeed)
        if (!activeFeed.connected || !activeFeed.provider_id || !activeFeed.broker_label) {
          setIntelligence([])
          setOverviewBars({})
          setPaper(nextPaper)
          setProtections([])
          setLeaderSymbol('')
          setNotice('MT5 is disconnected. Live cards remain empty rather than falling back to archived candles.')
          setLastUpdated(new Date().toISOString())
          return
        }
        const activeSource = activeFeed
        const [snapshot, paperResult, protectionResult, barResponses] = await Promise.all([
          api<{ items: MarketItem[] }>('/live-market/intelligence/snapshot?timeframe=1m').catch(() => ({ items: [] as MarketItem[] })),
          api<PaperState>('/live-market/paper/state?limit=500').catch(() => nextPaper),
          api<{ items: Protection[] }>('/risk/protection').catch(() => ({ items: [] as Protection[] })),
          Promise.all(PAIRS.map(symbol => api<{ items: Array<Record<string, any>> }>(`/live-market/bars?symbol=${symbol}&timeframe=1m&limit=1000`).catch(() => ({ items: [] as Array<Record<string, any>> })))),
        ])
        nextIntelligence = (snapshot.items || []).filter(item => item.provider_id === activeSource.provider_id && item.broker_label === activeSource.broker_label)
        nextPaper = paperResult
        nextProtections = protectionResult.items || []
        const barsByPair: Record<string, Bar[]> = {}
        PAIRS.forEach((symbol, index) => {
          const sourceRows = barResponses[index].items || []
          const scoped = sourceRows.filter(row => row.provider_id === activeSource.provider_id && row.broker_label === activeSource.broker_label)
          barsByPair[symbol] = normalizeBars(scoped, true)
        })
        setOverviewBars(barsByPair)
        setIntelligence(nextIntelligence)
        setPaper(nextPaper)
        setProtections(nextProtections)
        const ranked = nextIntelligence.flatMap(item => (item.candidates || []).map(candidate => ({ symbol: item.symbol, strength: finite(candidate.signal_strength) ?? 0 })))
          .sort((a, b) => b.strength - a.strength)
        const best = ranked[0]
        setLeaderSymbol(current => {
          const incumbent = ranked.find(item => item.symbol === current)
          if (!best) return ''
          if (!incumbent || current === best.symbol || best.strength >= incumbent.strength + 0.08) return best.symbol
          return current
        })
        setNotice('Live pair cards use completed 1m bars and the currently connected MT5 source. Rule strength is not a win probability.')
      } else {
        setFeed(null)
        setIntelligence([])
        const archived = await Promise.all(PAIRS.map(async symbol => {
          try {
            const response = await api<{ bars: Array<Record<string, any>> }>(`/market/bars?symbol=${symbol}&timeframe=1m&limit=1000`)
            return [symbol, normalizeBars(response.bars || [], false)] as const
          } catch { return [symbol, []] as const }
        }))
        const barsByPair = Object.fromEntries(archived) as Record<string, Bar[]>
        setOverviewBars(barsByPair)
        setPaper(nextPaper)
        setProtections([])
        setLeaderSymbol('')
        setNotice(mode === 'LIVE_REAL'
          ? 'Live-Real remains locked. All visible cards are explicitly archived reference data, not a live feed.'
          : 'Historical Paper monitor uses local archived 1m candles only. It does not represent a live market scan.')
      }
      setLastUpdated(new Date().toISOString())
    } catch (reason) {
      setError((reason as Error).message || 'Unable to load the seven-pair market monitor')
    } finally {
      if (!silent) setOverviewLoading(false)
    }
  }, [mode])

  const refreshDesk = useCallback(async (symbol = selectedSymbol, silent = false) => {
    if (!silent) setDeskLoading(true)
    setError('')
    try {
      let source: Feed | null = null
      if (mode === 'LIVE_PAPER') {
        source = await api<Feed>('/live-market/status')
        setFeed(source)
        if (!source.connected || !source.provider_id || !source.broker_label) {
          setChartBars({})
          setIntelligence([])
          setPaper({ positions: [], orders: [], fills: [] })
          setProtections([])
          setNotice('MT5 is disconnected. Live chart panes and live-paper records are cleared; archived data is not shown as live.')
          setLastUpdated(new Date().toISOString())
          return
        }
      } else {
        setFeed(null)
        setIntelligence([])
        setPaper({ positions: [], orders: [], fills: [] })
        setProtections([])
      }
      const responses = await Promise.all(DIRECT_TIMEFRAMES.map(async timeframe => {
        if (mode === 'LIVE_PAPER') {
          const response = await api<{ items: Array<Record<string, any>> }>(`/live-market/bars?symbol=${symbol}&timeframe=${timeframe}&limit=1000`)
          const scoped = (response.items || []).filter(row => row.provider_id === source?.provider_id && row.broker_label === source?.broker_label)
          return [timeframe, normalizeBars(scoped, true)] as const
        }
        const response = await api<{ bars: Array<Record<string, any>> }>(`/market/bars?symbol=${symbol}&timeframe=${timeframe}&limit=1000`)
        return [timeframe, normalizeBars(response.bars || [], false)] as const
      }))
      const data = Object.fromEntries(responses) as Partial<Record<Timeframe, Bar[]>>
      data['30m'] = aggregateThirtyMinutes(data['5m'] || [])
      setChartBars(data)
      if (mode === 'LIVE_PAPER') {
        const [paperResult, protectionResult, snapshotResult] = await Promise.allSettled([
          api<PaperState>('/live-market/paper/state?limit=500'),
          api<{ items: Protection[] }>('/risk/protection'),
          api<{ items: MarketItem[] }>('/live-market/intelligence/snapshot?timeframe=1m'),
        ])
        if (paperResult.status === 'fulfilled') setPaper(paperResult.value)
        if (protectionResult.status === 'fulfilled') setProtections(protectionResult.value.items || [])
        if (snapshotResult.status === 'fulfilled') {
          setIntelligence(snapshotResult.value.items.filter(item => item.provider_id === source?.provider_id && item.broker_label === source?.broker_label))
        } else setIntelligence([])
      }
      setLastUpdated(new Date().toISOString())
      setNotice(mode === 'LIVE_PAPER'
        ? 'Five panes are source-scoped. The 30m pane is derived only from six consecutive complete 5m bars.'
        : mode === 'LIVE_REAL'
          ? 'Real execution is locked; these panes show archive reference bars only.'
          : 'Historical panes use local archive bars. Historical per-trade replay is not yet available in the saved-run data.')
    } catch (reason) {
      setError((reason as Error).message || `Unable to load ${symbol} multi-timeframe charts`)
    } finally {
      if (!silent) setDeskLoading(false)
    }
  }, [mode, selectedSymbol])

  useEffect(() => {
    if (view !== 'monitor') return
    void refreshOverview()
    if (mode !== 'LIVE_PAPER') return
    const timer = window.setInterval(() => void refreshOverview(true), 15000)
    return () => window.clearInterval(timer)
  }, [refreshOverview, mode, view])

  useEffect(() => {
    if (view !== 'desk') return
    void refreshDesk(selectedSymbol)
    if (mode !== 'LIVE_PAPER') return
    const timer = window.setInterval(() => void refreshDesk(selectedSymbol, true), 15000)
    return () => window.clearInterval(timer)
  }, [view, selectedSymbol, mode, refreshDesk])

  const pairViews = useMemo<PairView[]>(() => PAIRS.map(symbol => {
    const item = intelligence.find(row => row.symbol === symbol)
    const candidate = [...(item?.candidates || [])].sort((a, b) => (finite(b.signal_strength) ?? 0) - (finite(a.signal_strength) ?? 0))[0]
    const score = candidate ? Math.round((finite(candidate.signal_strength) ?? 0) * 100) : null
    return { symbol, bars: overviewBars[symbol] || [], item, candidate, score }
  }).sort((a, b) => {
    if (a.symbol === leaderSymbol) return -1
    if (b.symbol === leaderSymbol) return 1
    if (a.score != null && b.score != null && a.score !== b.score) return b.score - a.score
    if (a.score != null && b.score == null) return -1
    if (a.score == null && b.score != null) return 1
    return PAIRS.indexOf(a.symbol) - PAIRS.indexOf(b.symbol)
  }), [intelligence, overviewBars, leaderSymbol])

  const openPositions = mode === 'LIVE_PAPER' ? paper.positions.filter(position => position.symbol === selectedSymbol && position.status === 'OPEN' &&
    position.provider_id === feed?.provider_id && position.broker_label === feed?.broker_label) : []
  const selectedProtection = protections.filter(item => openPositions.some(position => String(position.position_id) === String(item.position_id)))
  const selectedFills = mode === 'LIVE_PAPER' ? paper.fills.filter(fill => fill.symbol === selectedSymbol &&
    fill.provider_id === feed?.provider_id && fill.broker_label === feed?.broker_label) : []
  const selectedOrders = mode === 'LIVE_PAPER' ? paper.orders.filter(order => order.symbol === selectedSymbol &&
    order.provider_id === feed?.provider_id && order.broker_label === feed?.broker_label) : []
  const selectedItem = intelligence.find(item => item.symbol === selectedSymbol)
  const selectedQuote = selectedItem?.last_quote
  const candidates = [...(selectedItem?.candidates || [])].sort((a, b) => (finite(b.signal_strength) ?? 0) - (finite(a.signal_strength) ?? 0))
  const bestCandidate = candidates[0]
  const openPortfolioCount = mode === 'LIVE_PAPER' ? paper.positions.filter(position => position.status === 'OPEN' &&
    position.provider_id === feed?.provider_id && position.broker_label === feed?.broker_label).length : 0

  const buildBars = async () => {
    if (mode !== 'LIVE_PAPER' || !feed?.connected) return
    setBuilding(true)
    setError('')
    try {
      const results: string[] = []
      for (const timeframe of ['1m', '5m', '15m', '1h'] as const) {
        const result = await post('/live-market/bars/build', { timeframe, lookback_minutes: 1440 })
        results.push(`${timeframe}: ${result.inserted_bars ?? 0} new / ${result.revised_bars ?? 0} revised`)
      }
      await refreshOverview(true)
      if (view === 'desk') await refreshDesk(selectedSymbol, true)
      setNotice(`Completed-bar build finished · ${results.join(' · ')}. 30m bars are derived from complete 5m groups.`)
    } catch (reason) {
      setError((reason as Error).message || 'Unable to build bars from recorded ticks')
    } finally {
      setBuilding(false)
    }
  }

  const selectPair = (symbol: string) => {
    setSelectedSymbol(symbol)
    setView('desk')
  }

  const sourceName = mode === 'LIVE_PAPER'
    ? feed?.connected ? `${feed.broker_label} · ${feed.provider_id}` : 'MT5 disconnected'
    : mode === 'LIVE_REAL' ? 'Locked · archive reference only' : 'Local OHLC archive'
  const leader = pairViews.find(item => item.symbol === leaderSymbol && item.candidate)

  return <section className="tc36-root">
    {mode === 'LIVE_REAL' && <div className="tc36-banner locked"><b>LIVE-REAL LOCKED</b><span>No real account reads or broker order route exist. Every chart in this mode is archive reference data only.</span></div>}
    {mode === 'HISTORICAL_PAPER' && <div className="tc36-banner archive"><b>HISTORICAL PAPER</b><span>Local archived candles are used for inspection. This page does not reconstruct historical order-by-order replay.</span></div>}
    {mode === 'LIVE_PAPER' && <div className="tc36-banner live"><b>LIVE-PAPER / BROKER-SCOPED</b><span>Live quotes, completed bars and paper records are restricted to the currently connected MT5 provider and broker. No automatic order routing is performed here.</span></div>}

    {view === 'monitor' ? <>
      <div className="tc36-page-head"><div><span className="tc36-eyebrow">SEVEN-PAIR OPPORTUNITY MONITOR</span><h2>Market overview</h2><p>All configured Forex pairs · completed 1-minute candles · {sourceName}</p></div><div className="tc36-head-actions">
        {mode === 'LIVE_PAPER' && <button className="tc36-secondary" onClick={() => void buildBars()} disabled={building || !feed?.connected}>{building ? 'Building bars…' : 'Build 1m / 5m / 15m / 1h bars'}</button>}
        <button className="tc36-primary" onClick={() => void refreshOverview()} disabled={overviewLoading}>{overviewLoading ? 'Refreshing…' : 'Refresh all pairs'}</button>
      </div></div>
      {error && <div className="tc36-alert error">{error}</div>}
      {notice && <div className="tc36-alert info">{notice}</div>}
      {leader && <button className="tc36-leader" onClick={() => selectPair(leader.symbol)}>
        <span className="tc36-leader-label">CURRENT TOP-RANKED RESEARCH SETUP</span><strong>{leader.symbol}</strong><span>{leader.candidate?.direction} · {leader.candidate?.strategy_id} · rule strength {fmt(leader.score, 0)}/100</span><small>{leader.candidate?.reason} Select to open the full analysis desk.</small>
      </button>}
      <div className="tc36-monitor-meta"><span><b>7</b> pairs monitored</span><span>Cards reorder on candidate strength; the leader changes only when the current leader disappears or a challenger leads by at least 8 strength points.</span><span>Last refresh: {lastUpdated ? new Date(lastUpdated).toLocaleTimeString() : '—'}</span></div>
      <div className="tc36-pair-grid">{pairViews.map((pair, index) => {
        const quote = pair.item?.last_quote
        const spread = finite(quote?.spread) ?? (finite(quote?.ask) != null && finite(quote?.bid) != null ? Number(quote!.ask) - Number(quote!.bid) : null)
        const state = mode === 'LIVE_PAPER' ? (feed?.connected ? pair.item?.data_state || 'WAITING' : 'DISCONNECTED') : 'ARCHIVED'
        const regime = pair.item?.regime?.regime || (mode === 'LIVE_PAPER' ? 'WAITING_FOR_DATA' : trendOf(pair.bars))
        return <button key={pair.symbol} className={`tc36-pair-card ${pair.symbol === leaderSymbol ? 'leader' : ''}`} onClick={() => selectPair(pair.symbol)}>
          <div className="tc36-pair-top"><span className="tc36-rank">{index + 1}</span><strong>{pair.symbol}</strong><StatePill value={state} /></div>
          <MiniCandles bars={pair.bars} symbol={pair.symbol}/>
          <div className="tc36-pair-values"><div><small>Last close</small><b>{pair.bars.length ? px(pair.bars[pair.bars.length - 1].close, pair.symbol) : '—'}</b></div><div><small>Bid / Ask spread</small><b>{spread == null ? '—' : px(spread, pair.symbol)}</b></div><div><small>Rule strength</small><b>{pair.score == null ? 'No setup' : `${pair.score}/100`}</b></div></div>
          <div className="tc36-pair-foot"><span>{regime.replaceAll('_', ' ')}</span><span>{pair.candidate ? pair.candidate.direction : 'Monitoring'}</span></div>
          {pair.item?.block_reason && <small className="tc36-block-reason">{pair.item.block_reason}</small>}
          <span className="tc36-open-hint">Open analysis desk →</span>
        </button>
      })}</div>
      <div className="tc36-note"><b>Ranking boundary</b><span>The 0–100 display is the existing deterministic rule-strength value scaled for readability. It is not a win probability, expected return or profitability estimate. Candidates are read-only and are not persisted alerts or orders.</span></div>
    </> : <>
      <div className="tc36-desk-head"><div><button className="tc36-back" onClick={() => setView('monitor')}>← All seven pairs</button><span className="tc36-eyebrow">SELECTED PAIR WORKSTATION</span><h2>{selectedSymbol}</h2><p>{sourceName} · updated {lastUpdated ? new Date(lastUpdated).toLocaleTimeString() : '—'}</p></div><div className="tc36-head-actions"><button className="tc36-secondary" onClick={() => void refreshDesk(selectedSymbol)} disabled={deskLoading}>{deskLoading ? 'Refreshing…' : 'Refresh charts'}</button>{mode === 'LIVE_PAPER' && <button className="tc36-secondary" onClick={() => void buildBars()} disabled={building || !feed?.connected}>{building ? 'Building…' : 'Build bars'}</button>}</div></div>
      {error && <div className="tc36-alert error">{error}</div>}
      {notice && <div className="tc36-alert info">{notice}</div>}
      <div className="tc36-workstation">
        <aside className="tc36-sidebar left">
          <div className="tc36-side-heading"><span>LEFT SIDEBAR</span><b>Analysis & reasoning</b><small>Actual read-only outputs from current data and existing research rules.</small></div>
          <section className="tc36-side-section"><div className="tc36-side-title"><b>1. Market data validation</b><StatePill value={mode === 'LIVE_PAPER' ? selectedItem?.data_state || (feed?.connected ? 'WAITING' : 'DISCONNECTED') : 'ARCHIVED'} /></div><p>{selectedItem?.block_reason || (mode === 'LIVE_PAPER' ? 'Waiting for a fresh quote and complete 1m bars from the active broker.' : 'Archive data only; no live quote readiness is implied.')}</p><small>Quote age: {selectedQuote?.age_seconds == null ? '—' : `${fmt(selectedQuote.age_seconds, 1)}s`} · Bar age: {selectedItem?.last_bar_age_seconds == null ? '—' : `${fmt(selectedItem.last_bar_age_seconds, 1)}s`}</small></section>
          <section className="tc36-side-section"><div className="tc36-side-title"><b>2. Market regime</b><StatePill value={selectedItem?.regime?.regime || trendOf(chartBars['1m'] || [])} /></div><p>{selectedItem?.regime?.explanation || 'Regime classification is not available for this mode/source.'}</p><small>Rule strength: {selectedItem?.regime?.rule_strength == null ? '—' : `${fmt(Number(selectedItem.regime.rule_strength) * 100, 1)}/100`} · not probability</small></section>
          <section className="tc36-side-section"><b>3. Multi-timeframe context</b><div className="tc36-trend-list">{TIMEFRAMES.map(timeframe => <div key={timeframe}><span>{timeframe}</span><b>{trendOf(chartBars[timeframe] || [])}</b></div>)}</div><small>EMA20/EMA50 direction check over the bars loaded for each pane; a simple context label, not a strategy signal.</small></section>
          <section className="tc36-side-section"><div className="tc36-side-title"><b>4. Strategy candidates</b><StatePill value={candidates.length ? 'RESEARCH_ONLY' : 'NO_CANDIDATE'} /></div>{candidates.slice(0, 3).map(candidate => <div className="tc36-candidate" key={String(candidate.candidate_id)}><b>{candidate.direction} · {candidate.strategy_id}</b><small>Rule strength {fmt(Number(candidate.signal_strength) * 100, 1)}/100 · {candidate.regime}</small><p>{candidate.reason}</p></div>)}{!candidates.length && <p>No current candidate. Insufficient/stale bars or no strategy rule match is a valid no-trade outcome.</p>}</section>
          <section className="tc36-side-section"><b>5. Decision & portfolio gate</b><p>{bestCandidate ? 'A research candidate exists. It has not been passed to an order or marked risk-approved.' : 'No trade proposal is active for this pair. No order is being prepared.'}</p><div className="tc36-risk-row"><span>Open paper positions</span><b>{openPortfolioCount}</b></div><div className="tc36-risk-row"><span>Selected pair open</span><b>{openPositions.length ? 'Yes' : 'No'}</b></div><StatePill value="NO AUTO-EXECUTION"/><small>The portfolio risk governor is evaluated by the existing paper-order endpoint only when an operator explicitly submits a paper order.</small></section>
        </aside>

        <main className="tc36-chart-center">
          <div className="tc36-center-head"><div><span className="tc36-eyebrow">FIVE-TIMEFRAME VIEW</span><b>{selectedSymbol} · 1m / 5m / 15m / 30m / 1h</b></div><small>30m = six consecutive 5m candles. Time axis is UTC-normalized.</small></div>
          <div className="tc36-chart-grid">{TIMEFRAMES.map((timeframe, index) => <MultiTimeframeChart key={timeframe} bars={chartBars[timeframe] || []} symbol={selectedSymbol} timeframe={timeframe} positions={openPositions} protections={selectedProtection} fills={selectedFills} main={index === 0}/>)}</div>
          <div className="tc36-note"><b>Chart semantics</b><span>Entries and protection levels are overlaid only when their prices fall inside the visible chart range. Fill markers use recorded paper fill timestamps. Missing or incomplete candles are not interpolated. This page does not create, amend or close orders.</span></div>
        </main>

        <aside className="tc36-sidebar right">
          <div className="tc36-side-heading"><span>RIGHT SIDEBAR</span><b>Quotes & execution</b><small>Broker quote details and the existing simulated ledger.</small></div>
          <section className="tc36-side-section"><b>Market quote</b><div className="tc36-quote-grid"><div><small>Bid</small><strong>{px(selectedQuote?.bid, selectedSymbol)}</strong></div><div><small>Ask</small><strong>{px(selectedQuote?.ask, selectedSymbol)}</strong></div><div><small>Spread</small><strong>{selectedQuote?.spread == null ? '—' : px(selectedQuote.spread, selectedSymbol)}</strong></div><div><small>Quote age</small><strong>{selectedQuote?.age_seconds == null ? '—' : `${fmt(selectedQuote.age_seconds, 1)}s`}</strong></div></div><small>Last recorded broker quote · {timeText(selectedQuote?.event_time)} · {selectedQuote?.quality_status || 'ARCHIVE / UNKNOWN'}</small></section>
          <section className="tc36-side-section"><b>Open paper positions</b>{openPositions.map(position => {
            const protection = selectedProtection.find(item => String(item.position_id) === String(position.position_id))
            return <div className="tc36-position" key={String(position.position_id)}><div><b>{position.side} · {position.symbol}</b><StatePill value={position.status}/></div><div className="tc36-risk-row"><span>Entry</span><b>{px(position.entry_price, selectedSymbol)}</b></div><div className="tc36-risk-row"><span>Stop loss</span><b>{px(protection?.stop_loss_price, selectedSymbol)}</b></div><div className="tc36-risk-row"><span>Take profit</span><b>{px(protection?.take_profit_price, selectedSymbol)}</b></div><small>{fmt(position.quantity_units, 0)} base units · {position.broker_label || 'source not labelled'}</small></div>
          })}{!openPositions.length && <p>No open live-paper position for {selectedSymbol} in the active source.</p>}</section>
          <section className="tc36-side-section"><b>Order lifecycle</b>{selectedOrders.slice(0, 5).map(order => <div className="tc36-event-row" key={String(order.order_id)}><span>ORDER</span><div><b>{order.side} · {order.status}</b><small>{timeText(order.created_at)} · {fmt(order.quantity_units, 0)} units</small></div></div>)}{selectedFills.slice(0, 8).map(fill => <div className="tc36-event-row" key={String(fill.fill_id)}><span>{fill.fill_type}</span><div><b>{px(fill.fill_price, selectedSymbol)}</b><small>{timeText(fill.created_at)} · {fill.quote_tick_id || 'recorded quote'}</small></div></div>)}{!selectedOrders.length && !selectedFills.length && <p>No recorded paper order/fill events for this pair.</p>}</section>
          <section className="tc36-side-section"><b>Automation state</b><StatePill value="OBSERVATIONAL"/><p>The market monitor refreshes read-only data. It does not run autonomous strategy execution, auto-approve risk or submit paper orders.</p></section>
        </aside>
      </div>
    </>}
    <div className="tc36-foot"><span>NEXORA · MULTI-PAIR RESEARCH WORKSTATION</span><span>LIVE-REAL LOCKED · PAPER ONLY · SOURCE PROVENANCE SHOWN</span></div>
  </section>
}
