import { useEffect, useState } from 'react'
import { api, post } from './api'

type Snapshot = {
  configured: boolean
  policy: { account_equity_usd: number; daily_loss_limit_percent: number; max_drawdown_percent: number; enabled: number; baseline_at: string } | null
  status: { approved: boolean; enabled: boolean; status: string; reasons: string[]; today_realized_pnl_usd?: number; today_realized_loss_percent?: number; realized_equity_usd?: number; realized_drawdown_percent?: number; converted_close_count?: number; unconverted_close_count?: number }
  recent_realized_closes: Array<{position_id: string; closed_at: string; symbol: string; quote_currency: string; net_pnl_quote: number; net_pnl_usd: number | null; conversion_status: string; conversion_error: string | null}>
  notes: string[]
}

export default function PaperCircuitBreakerPanel() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [equity, setEquity] = useState('10000')
  const [dailyLimit, setDailyLimit] = useState('3')
  const [drawdownLimit, setDrawdownLimit] = useState('10')
  const [resetBaseline, setResetBaseline] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    try {
      const data = await api<Snapshot>('/risk/circuit-breaker')
      setSnapshot(data)
      if (data.policy) {
        setEquity(String(data.policy.account_equity_usd))
        setDailyLimit(String(data.policy.daily_loss_limit_percent))
        setDrawdownLimit(String(data.policy.max_drawdown_percent))
      }
    } catch (err) { setError((err as Error).message) }
  }
  useEffect(() => { void refresh() }, [])

  const configure = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      await post('/risk/circuit-breaker/configure', {
        account_equity_usd: Number(equity), daily_loss_limit_percent: Number(dailyLimit),
        max_drawdown_percent: Number(drawdownLimit), enabled: true,
        acknowledge_baseline_reset: resetBaseline,
      })
      setMessage('Paper circuit-breaker policy saved. Its realized-equity baseline starts now.')
      setResetBaseline(false); await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  const status = snapshot?.status
  return <section className="panel">
    <div className="panel-head"><div><div className="eyebrow">BUILD 2.7.0 / PAPER CIRCUIT BREAKERS</div><h2>Daily loss & realized drawdown limits</h2></div>
      <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh limits</button></div>
    {error && <div className="data-message data-error">{error}</div>}
    {message && <div className="data-message data-success">{message}</div>}
    <div className="data-kpis data-kpis-compact">
      <div className="data-kpi"><span>Policy state</span><b>{status?.status ?? 'CHECKING'}</b></div>
      <div className="data-kpi"><span>Today's realized P&amp;L</span><b>{status?.today_realized_pnl_usd == null ? '—' : `$${status.today_realized_pnl_usd.toFixed(2)}`}</b></div>
      <div className="data-kpi"><span>Daily realized loss</span><b>{status?.today_realized_loss_percent == null ? '—' : `${status.today_realized_loss_percent.toFixed(3)}%`}</b></div>
      <div className="data-kpi"><span>Realized drawdown</span><b>{status?.realized_drawdown_percent == null ? '—' : `${status.realized_drawdown_percent.toFixed(3)}%`}</b></div>
    </div>
    {status?.reasons?.map(reason => <div className="data-message data-error" key={reason}>{reason}</div>)}
    <div className="data-controls">
      <label>Baseline account equity (USD)<input type="number" min="1" step="any" value={equity} onChange={e => setEquity(e.target.value)} /></label>
      <label>Daily realized-loss limit (%)<input type="number" min="0.1" max="20" step="0.1" value={dailyLimit} onChange={e => setDailyLimit(e.target.value)} /></label>
      <label>Maximum realized drawdown (%)<input type="number" min="0.1" max="50" step="0.1" value={drawdownLimit} onChange={e => setDrawdownLimit(e.target.value)} /></label>
      {snapshot?.configured && <label><span>Baseline reset confirmation</span><select value={resetBaseline ? 'yes' : 'no'} onChange={e => setResetBaseline(e.target.value === 'yes')}><option value="no">Do not reset existing baseline</option><option value="yes">Confirm new baseline from now</option></select></label>}
      <button className="primary" onClick={() => void configure()} disabled={busy || !equity || !dailyLimit || !drawdownLimit || (Boolean(snapshot?.configured) && !resetBaseline)}>{busy ? 'Saving…' : snapshot?.configured ? 'Reset baseline & save policy' : 'Enable paper circuit breakers'}</button>
    </div>
    <p className="data-footnote">Only realized closed-position net P&amp;L converted into USD at close time is counted. Unrealized P&amp;L, open trade risk, financing and margin are excluded. If a close cannot be converted, new entries fail closed until you review it and explicitly reset the baseline. This policy applies only to the live-paper ledger. Limits are operator-configured controls, not recommended trading settings.</p>
  </section>
}
