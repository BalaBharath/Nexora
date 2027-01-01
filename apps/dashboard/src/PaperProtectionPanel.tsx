import { useEffect, useState } from 'react'
import { api, post } from './api'

type ProtectionItem = {
  position_id: string; symbol: string; side: 'LONG' | 'SHORT'; quantity_units: number
  entry_price: number; broker_label: string; stop_loss_price: number | null
  take_profit_price: number | null; protection_status: string | null
}

export default function PaperProtectionPanel() {
  const [items, setItems] = useState<ProtectionItem[]>([])
  const [positionId, setPositionId] = useState('')
  const [stop, setStop] = useState('')
  const [target, setTarget] = useState('')
  const [slippage, setSlippage] = useState('')
  const [commission, setCommission] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    try {
      const result = await api<{items: ProtectionItem[]}>('/risk/protection')
      setItems(result.items ?? [])
      if (!positionId && result.items?.length) setPositionId(result.items[0].position_id)
    } catch (err) { setError((err as Error).message) }
  }
  useEffect(() => { void refresh() }, [])

  const selected = items.find(item => item.position_id === positionId)
  const setLevels = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/risk/protection/set', {
        position_id: positionId,
        stop_loss_price: stop.trim() ? Number(stop) : null,
        take_profit_price: target.trim() ? Number(target) : null,
      }) as any
      setMessage(`Protective levels saved for ${selected?.symbol ?? positionId}.`)
      setStop(''); setTarget(''); await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  const check = async () => {
    if (!selected) return
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/risk/protection/check', {
        position_id: positionId, slippage_bps: Number(slippage),
        commission_bps_per_side: Number(commission),
      }) as any
      if (result.triggered) {
        setMessage(`${result.reason} triggered. Simulated close fill recorded; P&L is in quote currency.`)
      } else {
        setMessage(`No level reached. Current executable ${result.price_side}: ${Number(result.executable_price).toFixed(6)}.`)
      }
      await refresh()
    } catch (err) { setError((err as Error).message); await refresh() }
    finally { setBusy(false) }
  }

  return <section className="panel">
    <div className="panel-head"><div><div className="eyebrow">BUILD 2.6.0 / PROTECTIVE PAPER LEVELS</div><h2>Paper stop-loss & take-profit</h2></div>
      <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh positions</button></div>
    {error && <div className="data-message data-error">{error}</div>}
    {message && <div className="data-message data-success">{message}</div>}
    {!items.length && <div className="empty"><b>No open live-paper positions</b><span>Open a simulated position before attaching protective levels.</span></div>}
    {items.length > 0 && <>
      <div className="data-controls">
        <label>Open position<select value={positionId} onChange={e => setPositionId(e.target.value)}>{items.map(item => <option key={item.position_id} value={item.position_id}>{item.symbol} · {item.side} · {item.position_id.slice(0, 8)}</option>)}</select></label>
        <label>Stop-loss price<input type="number" min="0" step="any" placeholder="Optional" value={stop} onChange={e => setStop(e.target.value)} /></label>
        <label>Take-profit price<input type="number" min="0" step="any" placeholder="Optional" value={target} onChange={e => setTarget(e.target.value)} /></label>
        <button className="primary" onClick={() => void setLevels()} disabled={busy || !selected || (!stop.trim() && !target.trim())}>Save protection</button>
      </div>
      <div className="data-controls">
        <label>Exit slippage (bps)<input type="number" min="0" max="1000" step="0.1" value={slippage} onChange={e => setSlippage(e.target.value)} placeholder="Required" /></label>
        <label>Exit commission (bps/side)<input type="number" min="0" max="1000" step="0.1" value={commission} onChange={e => setCommission(e.target.value)} placeholder="Required" /></label>
        <button className="primary" onClick={() => void check()} disabled={busy || !selected || !selected.protection_status || !slippage.trim() || !commission.trim()}>Check & execute if triggered</button>
      </div>
      <div className="table-wrap"><table><thead><tr><th>Pair</th><th>Side</th><th>Base units</th><th>Stop</th><th>Target</th><th>Protection state</th><th>Broker</th></tr></thead>
        <tbody>{items.map(item => <tr key={item.position_id}><td><b>{item.symbol}</b></td><td>{item.side}</td><td>{item.quantity_units.toLocaleString()}</td><td>{item.stop_loss_price ?? '—'}</td><td>{item.take_profit_price ?? '—'}</td><td>{item.protection_status ?? 'NOT SET'}</td><td>{item.broker_label}</td></tr>)}</tbody></table></div>
    </>}
    <p className="data-footnote">Single-position checks remain user-triggered. The separately armed paper protection monitor is off by default and controlled in the Protection Monitor panel. LONG triggers use bid; SHORT triggers use ask. When a level is crossed, Nexora closes the simulated position using the existing fresh-quote paper-close path with the slippage and commission entered above. Polling gaps, gaps through a level and execution uncertainty can change the fill price. No broker orders are sent.</p>
  </section>
}
