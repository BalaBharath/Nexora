import { useEffect, useState } from 'react'
import { api } from './api'

type Item = {
  symbol: string
  state: string
  valid_tick_count: number
  invalid_tick_count: number
  updates_per_minute: number
  net_change_bps: number | null
  range_bps: number | null
  realized_volatility_bps: number | null
  uptick_count: number
  downtick_count: number
  unchanged_count: number
  directional_quote_imbalance: number | null
  current_spread_bps: number | null
  mean_spread_bps: number | null
  max_observed_gap_seconds: number | null
  quote_age_seconds: number | null
  last_quote: { bid: number; ask: number; event_time: string } | null
}
type Result = {
  computed_at: string
  window_seconds: number
  active_adapter_connected: boolean
  broker_label: string | null
  ready_pairs: number
  total_pairs: number
  items: Item[]
  interpretation: string
  live_trading_enabled: boolean
}
const n = (v: number | null, d = 2) => v == null || !Number.isFinite(v) ? '—' : v.toFixed(d)

export default function LiveMicrostructurePanel() {
  const [windowSeconds, setWindowSeconds] = useState(300)
  const [data, setData] = useState<Result | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const refresh = async () => {
    try {
      const result = await api<Result>(`/live-market/microstructure?window_seconds=${windowSeconds}`)
      setData(result)
      setError('')
    } catch (e) { setError((e as Error).message) }
  }
  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 5000)
    return () => window.clearInterval(timer)
  }, [windowSeconds])
  const refreshNow = async () => {
    setBusy(true)
    try { await refresh() } finally { setBusy(false) }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow">BUILD 4.7.0 / FAST QUOTE MICROSTRUCTURE</div>
          <h2>Live price movement and spread analysis</h2>
          <small className="data-footnote">{data?.broker_label ? `Source: ${data.broker_label} · ` : 'No active source · '}Derived only from recorded MT5 quote updates.</small>
        </div>
        <span className={`pill ${data?.ready_pairs ? 'implemented' : 'research-only'}`}>{data ? `${data.ready_pairs}/${data.total_pairs} READY` : 'CHECKING'}</span>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      <div className="data-controls">
        <label>Observation window
          <select value={windowSeconds} onChange={e => setWindowSeconds(Number(e.target.value))}>
            <option value={60}>1 minute</option><option value={300}>5 minutes</option><option value={900}>15 minutes</option>
          </select>
        </label>
        <button className="secondary" onClick={() => void refreshNow()} disabled={busy}>{busy ? 'Refreshing…' : 'Refresh analysis'}</button>
      </div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Pair</th><th>State</th><th>Updates/min</th><th>Net move (bps)</th><th>Range (bps)</th><th>Volatility (bps)</th><th>Up / down</th><th>Quote imbalance</th><th>Spread (bps)</th><th>Max quote gap</th></tr></thead>
          <tbody>{(data?.items ?? []).map(item => (
            <tr key={item.symbol}>
              <td><b>{item.symbol}</b></td>
              <td><span className={`pill ${item.state === 'READY' ? 'implemented' : 'research-only'}`}>{item.state}</span></td>
              <td>{n(item.updates_per_minute, 1)}</td><td>{n(item.net_change_bps, 2)}</td>
              <td>{n(item.range_bps, 2)}</td><td>{n(item.realized_volatility_bps, 3)}</td>
              <td>{item.uptick_count} / {item.downtick_count}</td>
              <td>{n(item.directional_quote_imbalance, 3)}</td><td>{n(item.current_spread_bps, 2)}</td>
              <td>{item.max_observed_gap_seconds == null ? '—' : `${n(item.max_observed_gap_seconds, 1)} s`}</td>
            </tr>
          ))}</tbody>
        </table>
        {!data?.items.length && <div className="empty"><b>No quote movement available</b><span>Connect MT5 and record valid two-sided quotes.</span></div>}
      </div>
      <p className="data-footnote">{data?.interpretation}</p>
      <p className="data-footnote">Directional quote imbalance is calculated separately per pair from midpoint uptick/downtick counts. It is not buyer/seller trade flow, executed volume, or a probability. Real execution disabled.</p>
    </section>
  )
}
