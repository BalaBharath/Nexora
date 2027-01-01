import { useCallback, useEffect, useState } from 'react'
import { api, post } from './api'

type MonitorStatus = {
  state: string; running: boolean; interval_seconds: number
  slippage_bps: number; commission_bps_per_side: number
  started_at: string | null; last_run_at: string | null
  run_count: number; checked_count: number; triggered_count: number
  error_count: number; last_error: string | null
}
type SweepResult = {
  status: string; protected_position_count: number; checked_count: number
  triggered_count: number; error_count: number
  results: Array<{ position_id: string; symbol: string; status: string; error?: string }>
}

const utc = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : '—'

export default function PaperProtectionMonitorPanel() {
  const [status, setStatus] = useState<MonitorStatus | null>(null)
  const [intervalSeconds, setIntervalSeconds] = useState('5')
  const [slippage, setSlippage] = useState('')
  const [commission, setCommission] = useState('')
  const [sweep, setSweep] = useState<SweepResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = useCallback(async () => {
    try { setStatus(await api<MonitorStatus>('/risk/protection/monitor')) }
    catch (err) { setError((err as Error).message) }
  }, [])
  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 3000)
    return () => window.clearInterval(timer)
  }, [refresh])

  const runSweep = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/risk/protection/check-all', {
        slippage_bps: Number(slippage), commission_bps_per_side: Number(commission),
      }) as SweepResult
      setSweep(result)
      setMessage(`Protection sweep: ${result.checked_count} checked, ${result.triggered_count} paper exits, ${result.error_count} errors.`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  const start = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      await post('/risk/protection/monitor/start', {
        interval_seconds: Number(intervalSeconds), slippage_bps: Number(slippage),
        commission_bps_per_side: Number(commission),
      })
      setMessage('Paper protection monitor armed. It checks immediately, then at the selected interval.')
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  const stop = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      await post('/risk/protection/monitor/stop')
      setMessage('Paper protection monitor stopped.')
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  return <section className="panel">
    <div className="panel-head"><div><div className="eyebrow">BUILD 2.9–3.1 / PROTECTION OPERATIONS</div><h2>Paper protection monitor</h2><small className="data-footnote">Manual sweep or explicitly armed simulated auto-close monitor · no broker orders</small></div>
      <span className={`pill ${status?.running ? 'implemented' : 'research-only'}`}>{status?.running ? 'MONITOR RUNNING' : status?.state === 'PAUSED_ERROR' ? 'PAUSED · REVIEW REQUIRED' : 'MONITOR STOPPED'}</span>
    </div>
    {error && <div className="data-message data-error">{error}</div>}
    {message && <div className="data-message data-success">{message}</div>}
    <div className="data-kpis data-kpis-compact">
      <div className="data-kpi"><span>Monitor state</span><b>{status?.state ?? 'CHECKING'}</b></div>
      <div className="data-kpi"><span>Sweeps</span><b>{status?.run_count ?? 0}</b></div>
      <div className="data-kpi"><span>Positions checked</span><b>{status?.checked_count ?? 0}</b></div>
      <div className="data-kpi"><span>Triggered paper exits</span><b>{status?.triggered_count ?? 0}</b></div>
    </div>
    <p className="data-footnote">Started: {utc(status?.started_at ?? null)} · Last sweep: {utc(status?.last_run_at ?? null)} · Errors: {status?.error_count ?? 0}</p>
    {status?.last_error && <div className="data-message data-error">{status.last_error}</div>}
    <div className="data-controls">
      <label>Check interval (seconds)<input type="number" min="1" max="60" step="1" value={intervalSeconds} onChange={e => setIntervalSeconds(e.target.value)} disabled={Boolean(status?.running)} /></label>
      <label>Exit slippage (bps/side)<input type="number" min="0" max="1000" step="0.1" value={slippage} onChange={e => setSlippage(e.target.value)} placeholder="Required; 0 allowed" /></label>
      <label>Exit commission (bps/side)<input type="number" min="0" max="1000" step="0.1" value={commission} onChange={e => setCommission(e.target.value)} placeholder="Required; 0 allowed" /></label>
      <button className="secondary" onClick={() => void runSweep()} disabled={busy || !slippage.trim() || !commission.trim()}>Check all protected positions now</button>
      <button className="primary" onClick={() => void start()} disabled={busy || Boolean(status?.running) || !slippage.trim() || !commission.trim() || Number(intervalSeconds) < 1 || Number(intervalSeconds) > 60}>Start monitor</button>
      <button className="secondary" onClick={() => void stop()} disabled={busy || !status?.running}>Stop monitor</button>
      <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh</button>
    </div>
    {sweep && <div className="table-wrap"><table><thead><tr><th>Pair</th><th>Position</th><th>Result</th><th>Error</th></tr></thead><tbody>
      {sweep.results.map(item => <tr key={item.position_id}><td><b>{item.symbol}</b></td><td>{item.position_id.slice(0, 8)}</td><td>{item.status}</td><td>{item.error ?? '—'}</td></tr>)}
    </tbody></table></div>}
    <p className="data-footnote">The monitor never starts automatically. Starting it requires a connected MT5 source and at least one ACTIVE protective level. Any per-position sweep error or unexpected worker failure pauses it with PAUSED · REVIEW REQUIRED; inspect quote reliability and the error before manually rearming. There is no automatic retry or rearm. It stops on MT5 disconnect or API shutdown and does not survive a backend restart. It checks the latest recorded broker quote at the selected polling interval; this is not a guaranteed stop, continuous tick surveillance, or a broker-side order. A quote gap or polling gap can cause a worse simulated close price. LIVE_TRADING_ENABLED remains false.</p>
  </section>
}
