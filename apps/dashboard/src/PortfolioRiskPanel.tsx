import { useCallback, useEffect, useState } from 'react'
import { api } from './api'

type RiskSnapshot = {
  mode: string
  policy: { max_open_positions: number; max_open_positions_per_symbol: number; policy_type: string }
  open_position_count: number
  remaining_position_slots: number
  positions_by_symbol: Record<string, number>
  open_positions: Array<{ position_id: string; symbol: string; side: string; quantity_units: number; entry_price: number; opened_at: string; broker_label: string }>
  limitations: string[]
  live_trading_enabled: boolean
}

function PortfolioRiskPanel() {
  const [snapshot, setSnapshot] = useState<RiskSnapshot | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const refresh = useCallback(async () => {
    setBusy(true)
    setError('')
    try {
      setSnapshot(await api<RiskSnapshot>('/risk/portfolio'))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => { void refresh() }, [refresh])

  return (
    <section className="panel">
      <div className="panel-head">
        <div><div className="eyebrow">BUILD 2.3–2.4 / PORTFOLIO GOVERNANCE</div><h2>Paper portfolio risk</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>{busy ? 'Refreshing…' : 'Refresh risk'}</button>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      {snapshot && <>
        <div className="data-kpis data-kpis-compact">
          <div className="data-kpi"><span>Open positions</span><b>{snapshot.open_position_count} / {snapshot.policy.max_open_positions}</b></div>
          <div className="data-kpi"><span>Available slots</span><b>{snapshot.remaining_position_slots}</b></div>
          <div className="data-kpi"><span>Per-pair limit</span><b>{snapshot.policy.max_open_positions_per_symbol}</b></div>
          <div className="data-kpi"><span>Execution mode</span><b>Paper only</b></div>
        </div>
        <div className="table-wrap"><table><thead><tr><th>Pair</th><th>Side</th><th>Quantity (base units)</th><th>Entry</th><th>Broker source</th><th>Opened (UTC)</th></tr></thead>
          <tbody>{snapshot.open_positions.map(position => <tr key={position.position_id}><td><b>{position.symbol}</b></td><td>{position.side}</td><td>{Number(position.quantity_units).toLocaleString()}</td><td>{position.entry_price}</td><td>{position.broker_label}</td><td>{new Date(position.opened_at).toLocaleString(undefined, { timeZone: 'UTC' })}</td></tr>)}</tbody>
        </table>{!snapshot.open_positions.length && <div className="empty"><b>No open live-paper positions</b><span>Portfolio concentration limits are currently unused.</span></div>}</div>
        <div className="data-footnote">Policy: at most {snapshot.policy.max_open_positions} concurrent live-paper positions and one open position per pair. This is an initial concentration guard, not a complete risk or margin model.</div>
        <ul className="data-footnote">{snapshot.limitations.map(item => <li key={item}>{item}</li>)}</ul>
      </>}
    </section>
  )
}

export default PortfolioRiskPanel
