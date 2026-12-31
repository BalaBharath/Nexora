import { useEffect, useState } from 'react'
import { api, post } from './api'

type Position = {
  position_id: string
  symbol: string
  broker_label: string
  side: 'LONG' | 'SHORT'
  quantity_units: number
  entry_price: number
  entry_commission: number
  status: string
  opened_at: string
  closed_at: string | null
  exit_price: number | null
  gross_pnl: number | null
  net_pnl: number | null
}
type PaperFill = {
  fill_id: string
  fill_type: 'ENTRY' | 'EXIT'
  created_at: string
  symbol: string
  broker_label: string
  side: 'LONG' | 'SHORT'
  quantity_units: number
  fill_price: number
  commission: number
  gross_pnl: number | null
  net_pnl: number | null
  quote_event_time: string
  quote_age_seconds: number
}
type PaperState = { positions: Position[]; orders: any[]; fills: PaperFill[]; simulated_only: boolean; live_trading_enabled: boolean }

export default function LivePaperPanel() {
  const [state, setState] = useState<PaperState | null>(null)
  const [symbol, setSymbol] = useState('EURUSD')
  const [side, setSide] = useState<'LONG' | 'SHORT'>('LONG')
  const [quantity, setQuantity] = useState('')
  const [slippage, setSlippage] = useState('')
  const [commission, setCommission] = useState('')
  const [entryKey, setEntryKey] = useState(() => `entry-${crypto.randomUUID()}`)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    try { setState(await api<PaperState>('/live-market/paper/state')); setError('') }
    catch (err) { setError((err as Error).message) }
  }
  useEffect(() => { void refresh() }, [])

  const openPosition = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/live-market/paper/orders', {
        symbol, side, quantity_units: Number(quantity), slippage_bps: Number(slippage),
        commission_bps_per_side: Number(commission), idempotency_key: entryKey,
      }) as any
      setMessage(`Paper ${side} opened for ${symbol}. Simulated fill: ${Number(result.position.entry_price).toFixed(6)}.`)
      setEntryKey(`entry-${crypto.randomUUID()}`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const closePosition = async (position: Position) => {
    const rawSlip = window.prompt('Exit slippage in basis points (use the same explicit assumption):', slippage)
    if (rawSlip === null) return
    const exitSlip = Number(rawSlip)
    if (!Number.isFinite(exitSlip) || exitSlip < 0) return
    const rawCommission = window.prompt('Exit commission in basis points per side:', commission)
    if (rawCommission === null) return
    const exitCommission = Number(rawCommission)
    if (!Number.isFinite(exitCommission) || exitCommission < 0) return
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post(`/live-market/paper/positions/${position.position_id}/close`, {
        slippage_bps: exitSlip, commission_bps_per_side: exitCommission,
        idempotency_key: `exit-${position.position_id}`,
      }) as any
      setMessage(`Paper position closed. Net simulated P&L: ${Number(result.fill.net_pnl).toFixed(4)} in quote currency.`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  return (
    <section className="panel">
      <div className="panel-head"><div><div className="eyebrow">BUILD 1.3.0 / SIMULATED-ONLY EXECUTION</div><h2>Live paper trading</h2>
        <small className="data-footnote">No broker orders · fills use the latest recorded bid/ask quote · not a profitability or execution guarantee</small></div>
        <span className="pill research-only">PAPER ONLY</span>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      {message && <div className="data-message data-success">{message}</div>}
      <div className="data-controls">
        <label>Forex pair<select value={symbol} onChange={e => setSymbol(e.target.value)}>{['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD'].map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Direction<select value={side} onChange={e => setSide(e.target.value as 'LONG' | 'SHORT')}><option value="LONG">LONG / Buy</option><option value="SHORT">SHORT / Sell</option></select></label>
        <label>Quantity (base units)<input type="number" min="1" step="1" placeholder="Required" value={quantity} onChange={e => setQuantity(e.target.value)} /></label>
        <label>Slippage (bps per side)<input type="number" min="0" step="0.1" placeholder="Required; 0 allowed" value={slippage} onChange={e => setSlippage(e.target.value)} /></label>
        <label>Commission (bps per side)<input type="number" min="0" step="0.1" placeholder="Required; 0 allowed" value={commission} onChange={e => setCommission(e.target.value)} /></label>
        <button className="primary" onClick={() => void openPosition()} disabled={busy || !quantity || Number(quantity) <= 0 || slippage.trim() === '' || commission.trim() === ''}>Open simulated position</button>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh paper state</button>
      </div>
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Paper orders</span><b>{state?.orders.length ?? 0}</b></div>
        <div className="data-kpi"><span>Open positions</span><b>{state?.positions.filter(p => p.status === 'OPEN').length ?? 0}</b></div>
        <div className="data-kpi"><span>Recorded fills</span><b>{state?.fills.length ?? 0}</b></div>
        <div className="data-kpi"><span>Live execution</span><b>DISABLED</b></div>
      </div>
      <div className="table-wrap">
        <table><thead><tr><th>Pair</th><th>Broker source</th><th>Side</th><th>Base units</th><th>Entry</th><th>Status</th><th>Net P&L (quote ccy)</th><th>Action</th></tr></thead>
          <tbody>{(state?.positions ?? []).map(position => <tr key={position.position_id}>
            <td><b>{position.symbol}</b></td><td>{position.broker_label}</td><td>{position.side}</td><td>{position.quantity_units.toLocaleString()}</td>
            <td>{position.entry_price.toFixed(6)}</td><td>{position.status}</td>
            <td>{position.net_pnl == null ? '—' : position.net_pnl.toFixed(4)}</td>
            <td>{position.status === 'OPEN' ? <button className="small-button" disabled={busy} onClick={() => void closePosition(position)}>Close paper position</button> : '—'}</td>
          </tr>)}</tbody>
        </table>
        {!state?.positions.length && <div className="empty"><b>No simulated positions</b><span>Start recording, wait for a fresh valid quote, then enter explicit paper assumptions above.</span></div>}
      </div>
      <div className="panel-head" style={{ marginTop: 18 }}>
        <div><div className="eyebrow">AUDIT TRAIL</div><h2>Recent simulated fills</h2></div>
        <span className="muted">Latest {state?.fills.length ?? 0}</span>
      </div>
      <div className="table-wrap">
        <table><thead><tr><th>Recorded at</th><th>Fill</th><th>Pair</th><th>Broker source</th><th>Side</th><th>Base units</th><th>Price</th><th>Commission</th><th>Quote age</th><th>Net P&amp;L</th></tr></thead>
          <tbody>{(state?.fills ?? []).map(fill => <tr key={fill.fill_id}>
            <td>{new Date(fill.created_at).toLocaleString()}</td><td>{fill.fill_type}</td><td><b>{fill.symbol}</b></td><td>{fill.broker_label}</td><td>{fill.side}</td>
            <td>{fill.quantity_units.toLocaleString()}</td><td>{fill.fill_price.toFixed(6)}</td><td>{fill.commission.toFixed(4)}</td>
            <td>{fill.quote_age_seconds.toFixed(1)} s</td><td>{fill.net_pnl == null ? '—' : fill.net_pnl.toFixed(4)}</td>
          </tr>)}</tbody>
        </table>
        {!state?.fills.length && <div className="empty"><b>No paper fills yet</b><span>Simulated entry and exit fills will appear here with their quote timestamps and costs.</span></div>}
      </div>
      <p className="data-footnote">Quantity is expressed in base-currency units, not broker lots. P&amp;L is expressed in the pair's quote currency and is not converted to account currency. Entry LONG fills at ask; entry SHORT at bid. Exit LONG fills at bid; exit SHORT at ask. User-entered slippage and commission are applied per side. No margin, financing, partial fills, queue position, liquidity impact or broker execution is modelled.</p>
    </section>
  )
}
