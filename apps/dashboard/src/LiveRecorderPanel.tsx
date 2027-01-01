import { useEffect, useState } from 'react'
import { api, post } from './api'

type RecorderSymbol = {
  symbol: string
  tick_count: number
  last_event_time: string | null
  last_event_age_seconds: number | null
  feed_state: string
  last_poll_at: string | null
  last_inserted_count: number
  last_error: string | null
}
type RecorderStatus = {
  running: boolean
  provider_id: string | null
  broker_label: string | null
  started_at: string | null
  last_cycle_at: string | null
  last_error: string | null
  cycles: number
  poll_interval_seconds: number
  tick_batch_size_per_symbol: number
  tick_count: number
  valid_tick_count: number
  items: RecorderSymbol[]
  note: string
}
type LiveBar = {
  bar_id: string
  symbol: string
  broker_label: string
  timeframe: string
  bar_open_time: string
  bar_close_time: string
  open: number
  high: number
  low: number
  close: number
  tick_count: number
  revision: number
}

const timeText = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : '—'
const lookbackForTimeframe = (value: string) => {
  const lookbacks: Record<string, number> = {
    '1m': 180, '5m': 360, '15m': 720, '30m': 1440,
    '1h': 4320, '4h': 20160, '1d': 259200,
  }
  return lookbacks[value] ?? 180
}

export default function LiveRecorderPanel() {
  const [status, setStatus] = useState<RecorderStatus | null>(null)
  const [bars, setBars] = useState<LiveBar[]>([])
  const [timeframe, setTimeframe] = useState('1m')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    try {
      const [recorder, barResult] = await Promise.all([
        api<RecorderStatus>('/live-market/recorder/status'),
        api<{ items: LiveBar[] }>(`/live-market/bars?timeframe=${timeframe}&limit=30`),
      ])
      setStatus(recorder)
      setBars(barResult.items ?? [])
      setError('')
    } catch (err) {
      setError((err as Error).message)
    }
  }

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => { void refresh() }, 5000)
    return () => window.clearInterval(timer)
  }, [timeframe])

  const control = async (action: 'start' | 'stop') => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post(`/live-market/recorder/${action}`) as RecorderStatus
      setStatus(result)
      setMessage(action === 'start' ? 'Continuous MT5 tick polling started.' : 'Tick recorder stopped. Saved ticks remain in the local database.')
      await refresh()
    } catch (err) {
      setError((err as Error).message)
    } finally { setBusy(false) }
  }

  const buildBars = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/live-market/bars/build', { timeframe, lookback_minutes: lookbackForTimeframe(timeframe) }) as {
        inserted_bars: number; revised_bars: number; unchanged_bars: number
      }
      setMessage(`${result.inserted_bars} new bars, ${result.revised_bars} revised, ${result.unchanged_bars} unchanged.`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div><div className="eyebrow">BUILD 1.1.0 / CONTINUOUS TICK RESEARCH</div><h2>MT5 tick recorder</h2>
          <small className="data-footnote">{status?.broker_label ? `Source: ${status.broker_label} · ` : ''}Polling-based tick-history retrieval · append-only local storage · real execution disabled</small></div>
        <span className={`pill ${status?.running ? 'implemented' : 'research-only'}`}>{status?.running ? 'RECORDING' : 'STOPPED'}</span>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      {message && <div className="data-message data-success">{message}</div>}
      {status?.last_error && <div className="data-message data-error">Recorder warning: {status.last_error}</div>}
      <div className="data-controls">
        <button className="primary" onClick={() => void control('start')} disabled={busy || !!status?.running}>Start recording</button>
        <button className="secondary" onClick={() => void control('stop')} disabled={busy || !status?.running}>Stop recording</button>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh</button>
      </div>
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Total saved ticks</span><b>{(status?.tick_count ?? 0).toLocaleString()}</b></div>
        <div className="data-kpi"><span>Valid quote ticks</span><b>{(status?.valid_tick_count ?? 0).toLocaleString()}</b></div>
        <div className="data-kpi"><span>Poll cycles</span><b>{status?.cycles ?? 0}</b></div>
        <div className="data-kpi"><span>Poll interval</span><b>{status?.poll_interval_seconds ?? '—'} s</b></div>
      </div>
      <div className="table-wrap">
        <table><thead><tr><th>Pair</th><th>Saved ticks</th><th>Latest tick time (UTC)</th><th>Age (s)</th><th>Feed</th><th>Last poll</th><th>Last batch</th><th>Status</th></tr></thead>
          <tbody>{(status?.items ?? []).map(item => <tr key={item.symbol}>
            <td><b>{item.symbol}</b></td><td>{item.tick_count.toLocaleString()}</td><td>{timeText(item.last_event_time)}</td>
            <td>{item.last_event_age_seconds == null ? '—' : item.last_event_age_seconds.toFixed(1)}</td>
            <td><span className={`pill ${item.feed_state === 'FRESH' ? 'implemented' : 'research-only'}`}>{item.feed_state}</span></td>
            <td>{timeText(item.last_poll_at)}</td><td>{item.last_inserted_count}</td>
            <td>{item.last_error ? <><span className="pill research-only">ERROR</span><small>{item.last_error}</small></> : <span className="pill implemented">OK</span>}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <div className="panel-head" style={{ marginTop: 18 }}>
        <div><div className="eyebrow">BUILD 1.2.0 / LIVE BAR BUILDER</div><h2>Completed quote bars</h2></div>
        <div className="data-controls">
          <label>Timeframe<select value={timeframe} onChange={e => setTimeframe(e.target.value)}>{['1m','5m','15m','30m','1h','4h','1d'].map(x => <option key={x}>{x}</option>)}</select></label>
          <button className="secondary" onClick={() => void buildBars()} disabled={busy}>Build completed bars</button>
        </div>
      </div>
      <div className="table-wrap">
        <table><thead><tr><th>Pair</th><th>Broker source</th><th>Timeframe</th><th>Open (UTC)</th><th>Open</th><th>High</th><th>Low</th><th>Close</th><th>Ticks</th><th>Revision</th></tr></thead>
          <tbody>{bars.map(bar => <tr key={bar.bar_id}><td><b>{bar.symbol}</b></td><td>{bar.broker_label}</td><td>{bar.timeframe}</td><td>{timeText(bar.bar_open_time)}</td>
            <td>{bar.open.toFixed(6)}</td><td>{bar.high.toFixed(6)}</td><td>{bar.low.toFixed(6)}</td><td>{bar.close.toFixed(6)}</td><td>{bar.tick_count}</td><td>{bar.revision}</td></tr>)}</tbody>
        </table>
        {!bars.length && <div className="empty"><b>No completed live bars yet</b><span>Start the tick recorder and wait for a full timeframe bucket to close.</span></div>}
      </div>
      <p className="data-footnote">Bars are UTC-aligned and based on mid-price (bid+ask)/2, with bid/ask OHLC retained. Only completed buckets are published. Late-arriving ticks create append-only bar revisions. Empty market periods do not generate synthetic candles. FRESH/STALE is based on last quote age; a market closure can naturally appear STALE.</p>
      <p className="data-footnote">MT5 tick retrieval is polled through the terminal's bounded history API; it is not a guaranteed lossless low-latency streaming feed. Monitor gaps and broker availability. Saved tick history is append-only and can grow quickly; stop recording when not actively collecting.</p>
    </section>
  )
}
