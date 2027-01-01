import { useEffect, useState } from 'react'
import { api } from './api'

type FeedItem = {
  symbol: string
  source_symbol: string
  feed_state: string
  reason: string
  tick_age_seconds: number | null
  last_poll_age_seconds: number | null
  ticks_last_60s: number
  ticks_last_5m: number
  invalid_ticks_last_5m: number
  median_tick_gap_ms: number | null
  max_tick_gap_ms: number | null
  last_inserted_count: number
  last_error: string | null
  spread_bps: number | null
  quote: { bid: number | null; ask: number | null } | null
}
type FeedHealth = {
  overall_status: string
  connected: boolean
  recorder_running: boolean
  broker_label: string | null
  generated_at: string
  fresh_pairs: number
  total_pairs: number
  poll_interval_seconds: number
  items: FeedItem[]
  interpretation: string
  safety: { network_requests: number; database_rows_written: number; archive_writes: number; live_trading_enabled: boolean }
}
const n = (v: number | null, d = 1) => v == null || !Number.isFinite(v) ? '—' : v.toFixed(d)
const t = (v: string) => new Date(v).toLocaleTimeString()

export default function LiveFeedHealthPanel() {
  const [data, setData] = useState<FeedHealth | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const refresh = async () => {
    try {
      const result = await api<FeedHealth>('/live-market/feed-health')
      setData(result)
      setError('')
    } catch (e) {
      setError((e as Error).message)
    }
  }
  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 5000)
    return () => window.clearInterval(timer)
  }, [])
  const refreshNow = async () => {
    setBusy(true)
    try { await refresh() } finally { setBusy(false) }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow">BUILD 4.6.0 / LIVE FEED HEALTH</div>
          <h2>Live quote health monitor</h2>
          <small className="data-footnote">
            {data?.broker_label ? `Broker source: ${data.broker_label} · ` : 'No active broker source · '}
            Observational diagnostics only; no data is downloaded by this panel.
          </small>
        </div>
        <span className={`pill ${data?.overall_status === 'ALL_PAIRS_FRESH' ? 'implemented' : 'research-only'}`}>
          {data?.overall_status ?? 'CHECKING'}
        </span>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      <div className="data-controls">
        <button className="secondary" onClick={() => void refreshNow()} disabled={busy}>{busy ? 'Refreshing…' : 'Refresh health'}</button>
      </div>
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Fresh pairs</span><b>{data ? `${data.fresh_pairs}/${data.total_pairs}` : '—'}</b></div>
        <div className="data-kpi"><span>Recorder</span><b>{data?.recorder_running ? 'RUNNING' : 'STOPPED'}</b></div>
        <div className="data-kpi"><span>Poll interval</span><b>{data ? `${data.poll_interval_seconds}s` : '—'}</b></div>
        <div className="data-kpi"><span>Live orders</span><b>DISABLED</b></div>
      </div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Pair</th><th>Source symbol</th><th>Feed state</th><th>Quote age</th><th>Ticks / 1m</th><th>Ticks / 5m</th><th>Median gap</th><th>Spread (bps)</th><th>Invalid / 5m</th></tr></thead>
          <tbody>{(data?.items ?? []).map(item => <tr key={item.symbol}>
            <td><b>{item.symbol}</b></td><td>{item.source_symbol}</td>
            <td title={item.reason}><span className={`pill ${item.feed_state === 'FRESH' ? 'implemented' : 'research-only'}`}>{item.feed_state}</span></td>
            <td>{n(item.tick_age_seconds)}</td><td>{item.ticks_last_60s.toLocaleString()}</td>
            <td>{item.ticks_last_5m.toLocaleString()}</td><td>{item.median_tick_gap_ms == null ? '—' : `${n(item.median_tick_gap_ms, 0)} ms`}</td>
            <td>{n(item.spread_bps, 2)}</td><td>{item.invalid_ticks_last_5m}</td>
          </tr>)}</tbody>
        </table>
        {!data?.items.length && <div className="empty"><b>No live feed health records</b><span>Connect MT5 and start the existing tick recorder to populate this view.</span></div>}
      </div>
      <p className="data-footnote">{data?.interpretation}</p>
      {data?.generated_at && <p className="data-footnote">Updated {t(data.generated_at)} · Network requests: {data.safety.network_requests} · Database writes: {data.safety.database_rows_written} · archive writes: {data.safety.archive_writes} · real execution disabled.</p>}
    </section>
  )
}
