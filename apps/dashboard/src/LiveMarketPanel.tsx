import { useEffect, useState } from 'react'
import { api, post } from './api'

type LiveQuote = {
  symbol: string
  source_symbol: string
  event_time: string | null
  source_event_ts_ms: number | null
  server_utc_offset_seconds: number | null
  bid: number | null
  ask: number | null
  spread: number | null
  spread_points: number | null
  age_seconds: number | null
  quality_status: string
  error: string | null
}

type LiveStatus = {
  enabled: boolean
  data_terms_acknowledged: boolean
  connected: boolean
  provider_id: string
  broker_label: string | null
  terminal_name: string | null
  connected_at: string | null
  last_snapshot_at: string | null
  last_error: string | null
  latest_quotes: LiveQuote[]
  server_utc_offset_hours: number
  live_trading_enabled: boolean
  note: string
}

const formatPrice = (value: number | null) => value == null ? '—' : value.toFixed(6)
const formatTime = (value: string | null) => value ? new Date(value).toLocaleString() : '—'
const formatUtcTime = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : '—'
const formatUtcOffset = (hours: number) => {
  const totalMinutes = Math.round(Math.abs(hours) * 60)
  const sign = hours >= 0 ? '+' : '-'
  const hh = String(Math.floor(totalMinutes / 60)).padStart(2, '0')
  const mm = String(totalMinutes % 60).padStart(2, '0')
  return `UTC${sign}${hh}:${mm}`
}

function LiveMarketPanel() {
  const [status, setStatus] = useState<LiveStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    try {
      const result = await api<LiveStatus>('/live-market/status')
      setStatus(result)
      setError('')
    } catch (err) {
      setError((err as Error).message)
    }
  }

  useEffect(() => { void refresh() }, [])

  const run = async (action: 'connect' | 'snapshot' | 'disconnect') => {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const result = await post(`/live-market/${action}`) as LiveStatus & { valid_quote_count?: number; quote_count?: number }
      if (action === 'snapshot') {
        setMessage(`Saved ${result.quote_count ?? 0} broker quote snapshots; ${result.valid_quote_count ?? 0} passed basic quote checks.`)
      } else if (action === 'connect') {
        setMessage(`Connected to ${result.broker_label ?? 'MT5 terminal'}. Capture a snapshot to inspect the seven pairs.`)
      } else {
        setMessage('MT5 terminal connection closed.')
      }
      await refresh()
    } catch (err) {
      setError((err as Error).message)
      await refresh()
    } finally {
      setBusy(false)
    }
  }

  const latest = status?.latest_quotes ?? []
  const offsetLabel = status ? formatUtcOffset(status.server_utc_offset_hours) : '—'

  return (
    <section className="panel live-market-panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow">BUILD 1.0.1 / READ-ONLY LIVE DATA</div>
          <h2>MT5 broker quote bridge</h2>
          <small className="data-footnote">{status?.connected ? `Connected · ${status.broker_label ?? 'Broker terminal'}` : 'Not connected'} · Adapter {status?.enabled ? 'enabled' : 'disabled'} · Real execution disabled</small>
          <small className="data-footnote">Configured MT5 server timestamp correction: {offsetLabel}</small>
        </div>
        <span className={`pill ${status?.connected ? 'implemented' : 'research-only'}`}>{status?.connected ? 'CONNECTED' : 'DISCONNECTED'}</span>
      </div>

      {error && <div className="data-message data-error">{error}</div>}
      {message && <div className="data-message data-success">{message}</div>}

      <div className="data-controls">
        <button className="primary" onClick={() => void run('connect')} disabled={busy || !status?.enabled || !status?.data_terms_acknowledged || !!status?.connected}>Connect MT5</button>
        <button className="secondary" onClick={() => void run('snapshot')} disabled={busy || !status?.connected}>Capture quote snapshot</button>
        <button className="secondary" onClick={() => void run('disconnect')} disabled={busy || !status?.connected}>Disconnect</button>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh status</button>
      </div>

      {!status?.enabled || !status?.data_terms_acknowledged ? (
        <p className="data-footnote">To enable: review your broker's data-use terms, then set NEXORA_MT5_LIVE_DATA_ENABLED=true and NEXORA_MT5_DATA_TERMS_CONFIRMED=true in the local .env. Install the optional adapter from requirements-mt5.txt and restart the backend. No login or password belongs in Nexora's .env.</p>
      ) : (
        <p className="data-footnote">Open MT5 and sign in manually (a demo account is recommended for first validation). Keep the terminal connected and the seven Forex symbols available. If your broker uses suffixes, map the MT5 symbols in .env. Nexora does not request account details or submit orders.</p>
      )}

      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Broker</span><b>{status?.broker_label ?? '—'}</b><small>Terminal-reported label</small></div>
        <div className="data-kpi"><span>Connected since</span><b>{status?.connected_at ? formatTime(status.connected_at) : '—'}</b><small>Local session</small></div>
        <div className="data-kpi"><span>Last snapshot</span><b>{status?.last_snapshot_at ? formatTime(status.last_snapshot_at) : '—'}</b><small>Last manual capture</small></div>
        <div className="data-kpi"><span>Pairs with snapshots</span><b>{latest.length} / 7</b><small>Saved latest quote per pair</small></div>
      </div>

      <div className="table-wrap">
        <table>
          <thead><tr><th>Pair</th><th>MT5 symbol</th><th>Bid</th><th>Ask</th><th>Spread</th><th>Quote time (UTC)</th><th>Age (s)</th><th>Quality</th></tr></thead>
          <tbody>
            {latest.map(item => (
              <tr key={item.symbol}>
                <td><b>{item.symbol}</b></td><td>{item.source_symbol}</td>
                <td>{formatPrice(item.bid)}</td><td>{formatPrice(item.ask)}</td>
                <td>{item.spread == null ? '—' : item.spread.toFixed(6)}</td>
                <td>{formatUtcTime(item.event_time)}</td><td>{item.age_seconds == null ? '—' : item.age_seconds.toFixed(1)}</td>
                <td><span className={`pill ${item.quality_status === 'VALID' ? 'implemented' : 'research-only'}`}>{item.quality_status}</span>{item.error ? <small>{item.error}</small> : null}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!latest.length && <div className="empty"><b>No live quote snapshots yet</b><span>Enable the optional adapter and capture a snapshot from a connected MT5 terminal.</span></div>}
      </div>
      <p className="data-footnote">{status?.note ?? 'Quotes are broker-specific and must not be blended as a global consolidated Forex price.'} Snapshot history is append-only in the local database. This build does not continuously record every tick or feed the strategies yet.</p>
      {status?.last_error && <div className="data-message data-error">Last connection error: {status.last_error}</div>}
    </section>
  )
}

export default LiveMarketPanel
