import { useEffect, useState } from 'react'
import { api, post } from './api'

type QuoteItem = { symbol: string; status: string; age_seconds: number | null; reason: string }
type Snapshot = {
  inspected_at: string
  overall_status: string
  max_quote_age_seconds: number
  summary: Record<string, number>
  items: QuoteItem[]
  audit_id?: string
  note: string
}

function PaperQuoteReliabilityPanel() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [history, setHistory] = useState<any[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const refresh = async () => {
    setBusy(true)
    setError('')
    try {
      const [current, audits] = await Promise.all([
        api<Snapshot>('/risk/reliability'),
        api<{ items: any[] }>('/risk/reliability/history?limit=10'),
      ])
      setSnapshot(current)
      setHistory(audits.items ?? [])
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }
  const audit = async () => {
    setBusy(true); setError('')
    try {
      const result = await post('/risk/reliability/audit') as Snapshot
      setSnapshot(result)
      const audits = await api<{ items: any[] }>('/risk/reliability/history?limit=10')
      setHistory(audits.items ?? [])
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [])
  return <section className="panel">
    <div className="panel-head"><div><div className="eyebrow">BUILD 3.2.0 · QUOTE QUALITY</div><h2>Paper protection feed reliability</h2><small className="data-footnote">Local recorded-quote inspection for the seven configured pairs. No feed connection or monitor control is performed.</small></div>
      <div><button className="secondary" onClick={() => void refresh()} disabled={busy}>Inspect</button> <button className="primary" onClick={() => void audit()} disabled={busy}>Inspect &amp; save audit</button></div>
    </div>
    {error && <div className="data-message data-error">{error}</div>}
    {snapshot && <>
      <div className="quality-banner"><div><span>Overall quote state</span><b className={`quality-state ${snapshot.overall_status.toLowerCase()}`}>{snapshot.overall_status}</b></div>
        <div><span>Fresh</span><b>{snapshot.summary.fresh ?? 0} / 7</b></div>
        <div><span>Stale / invalid</span><b>{(snapshot.summary.stale ?? 0) + (snapshot.summary.invalid ?? 0)}</b></div>
        <div><span>Missing / disconnected</span><b>{(snapshot.summary.missing ?? 0) + (snapshot.summary.disconnected ?? 0)}</b></div>
      </div>
      <div className="table-wrap"><table><thead><tr><th>Pair</th><th>State</th><th>Quote age</th><th>Reason</th></tr></thead><tbody>
        {snapshot.items.map(item => <tr key={item.symbol}><td><b>{item.symbol}</b></td><td>{item.status}</td><td>{item.age_seconds == null ? '—' : `${item.age_seconds.toFixed(1)}s`}</td><td>{item.reason}</td></tr>)}
      </tbody></table></div>
      <p className="data-footnote">Checked {new Date(snapshot.inspected_at).toLocaleString()} · Maximum age {snapshot.max_quote_age_seconds}s · An audit records the snapshot; it does not automatically pause or resume the protection monitor.</p>
    </>}
    <div className="panel-head"><div><h3>Recent reliability audits</h3></div><span className="muted">Append-only · latest 10</span></div>
    {history.map(item => <div className="nx-run-row" key={item.audit_id}><div><b>{item.overall_status}</b><small>{new Date(item.inspected_at).toLocaleString()}</small></div><code>{item.audit_id}</code></div>)}
    {!history.length && <div className="empty"><b>No reliability audit yet</b><span>Use “Inspect &amp; save audit” to record the current local quote state.</span></div>}
  </section>
}

export default PaperQuoteReliabilityPanel
