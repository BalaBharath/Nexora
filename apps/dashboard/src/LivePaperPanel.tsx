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
type Readiness = {
  symbol: string
  ready: boolean
  can_open_paper_fill: boolean
  reason: string
  adapter_connected: boolean
  provider_id: string | null
  broker_label: string | null
  recorder_running: boolean
  recorder_feed_state: string
  recorder_cycles: number
  quote: { bid: number | null; ask: number | null; spread: number | null; age_seconds: number; event_time: string; quality_status: string } | null
  maximum_quote_age_seconds: number
  live_trading_enabled: boolean
  paper_only: boolean
}

const price = (value: number | null | undefined) => value == null ? '—' : value.toFixed(6)
const utc = (value: string | null | undefined) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : '—'

export default function LivePaperPanel() {
  const [state, setState] = useState<PaperState | null>(null)
  const [readiness, setReadiness] = useState<Readiness | null>(null)
  const [symbol, setSymbol] = useState('EURUSD')
  const [side, setSide] = useState<'LONG' | 'SHORT'>('LONG')
  const [quantity, setQuantity] = useState('')
  const [accountEquity, setAccountEquity] = useState('')
  const [riskPercent, setRiskPercent] = useState('1')
  const [stopLossPrice, setStopLossPrice] = useState('')
  const [sizeResult, setSizeResult] = useState<any>(null)
  const [sizingBusy, setSizingBusy] = useState(false)
  const [slippage, setSlippage] = useState('')
  const [commission, setCommission] = useState('')
  const [entryKey, setEntryKey] = useState(() => `entry-${crypto.randomUUID()}`)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    try {
      const [paper, status] = await Promise.all([
        api<PaperState>('/live-market/paper/state'),
        api<Readiness>(`/live-market/paper/readiness?symbol=${symbol}`),
      ])
      setState(paper)
      setReadiness(status)
      setError('')
    } catch (err) { setReadiness(null); setError((err as Error).message) }
  }

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 3000)
    return () => window.clearInterval(timer)
  }, [symbol])

  const calculateSize = async () => {
    setSizingBusy(true); setError(''); setMessage('')
    try {
      const result = await post('/risk/size', {
        symbol, side, account_equity_usd: Number(accountEquity),
        risk_percent: Number(riskPercent), stop_loss_price: Number(stopLossPrice),
      }) as any
      setSizeResult(result)
      if (result.position_preflight_approved) {
        setQuantity(String(result.quantity_units))
        setMessage(`Sizing proposal ready: ${Number(result.quantity_units).toLocaleString()} base units. No order was placed.`)
      } else {
        setQuantity('')
        setError((result.position_preflight_reasons ?? ['Portfolio preflight rejected this proposal.']).join(' '))
      }
    } catch (err) { setSizeResult(null); setError((err as Error).message) }
    finally { setSizingBusy(false) }
  }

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
    } catch (err) { setError((err as Error).message); await refresh() }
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
      setMessage(`Paper position closed. Net simulated P&L: ${Number(result.position.net_pnl ?? 0).toFixed(4)} in quote currency.`)
      await refresh()
    } catch (err) { setError((err as Error).message); await refresh() }
    finally { setBusy(false) }
  }

  const canOpen = readiness?.can_open_paper_fill === true

  return (
    <section className="panel">
      <div className="panel-head"><div><div className="eyebrow">BUILD 1.4.0 / LIVE-QUOTE PAPER EXECUTION</div><h2>Live paper trading</h2>
        <small className="data-footnote">Build 5.4 shared paper ledger · active MT5 bid/ask quote · no broker orders</small></div>
        <span className={`pill ${canOpen ? 'implemented' : 'research-only'}`}>{canOpen ? 'LIVE QUOTE READY' : 'WAITING FOR LIVE QUOTE'}</span>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      {message && <div className="data-message data-success">{message}</div>}
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>MT5 adapter</span><b>{readiness?.adapter_connected ? 'CONNECTED' : 'DISCONNECTED'}</b><small>{readiness?.broker_label ?? 'No active broker source'}</small></div>
        <div className="data-kpi"><span>Tick recorder</span><b>{readiness?.recorder_running ? 'RUNNING' : 'STOPPED'}</b><small>{readiness?.recorder_cycles ?? 0} polling cycles</small></div>
        <div className="data-kpi"><span>Selected pair feed</span><b>{readiness?.recorder_feed_state ?? 'CHECKING'}</b><small>{readiness?.quote ? `${readiness.quote.age_seconds.toFixed(1)} s old` : 'No recorded quote'}</small></div>
        <div className="data-kpi"><span>Live execution</span><b>DISABLED</b><small>Paper only</small></div>
      </div>
      <div className={`data-message ${canOpen ? 'data-success' : 'data-error'}`}>
        {readiness?.reason ?? 'Checking the active MT5 quote source…'}
      </div>
      {readiness?.quote && <p className="data-footnote">
        {symbol} · Bid {price(readiness.quote.bid)} · Ask {price(readiness.quote.ask)} · Spread {price(readiness.quote.spread)} ·
        Quote time {utc(readiness.quote.event_time)} · {readiness.quote.quality_status} · maximum age {readiness.maximum_quote_age_seconds}s
      </p>}
      <div className="panel-head" style={{ marginTop: 18 }}>
        <div><div className="eyebrow">BUILD 2.5.0 / LIVE-QUOTE RISK SIZING</div><h2>Position size calculator</h2></div>
      </div>
      <div className="data-controls">
        <label>Account equity (USD)<input type="number" min="1" step="any" placeholder="Enter your paper equity" value={accountEquity} onChange={e => { setAccountEquity(e.target.value); setSizeResult(null); setQuantity('') }} /></label>
        <label>Risk per trade (%)<input type="number" min="0.01" max="2" step="0.01" value={riskPercent} onChange={e => { setRiskPercent(e.target.value); setSizeResult(null); setQuantity('') }} /></label>
        <label>Stop-loss price (sizing only)<input type="number" min="0" step="any" placeholder="Enter price level" value={stopLossPrice} onChange={e => { setStopLossPrice(e.target.value); setSizeResult(null); setQuantity('') }} /></label>
        <button className="primary" onClick={() => void calculateSize()} disabled={sizingBusy || !canOpen || !accountEquity || Number(accountEquity) <= 0 || !stopLossPrice || Number(stopLossPrice) <= 0 || !riskPercent || Number(riskPercent) < 0.01 || Number(riskPercent) > 2}>{sizingBusy ? 'Calculating…' : 'Calculate position size'}</button>
      </div>
      {sizeResult && <div className={`data-message ${sizeResult.position_preflight_approved ? 'data-success' : 'data-error'}`}>
        <b>{Number(sizeResult.quantity_units).toLocaleString()} base units</b> · Estimated stop risk ${Number(sizeResult.estimated_stop_loss_usd).toFixed(2)} USD · {Number(sizeResult.stop_distance_pips).toFixed(1)} pips · Quote age {Number(sizeResult.quote_source.age_seconds).toFixed(1)}s.
        <div className="data-footnote">Quote conversion: {Number(sizeResult.quote_to_usd_rate).toFixed(8)} USD per {sizeResult.quote_currency}. {sizeResult.position_preflight_approved ? 'Concentration preflight passed; quantity copied into the paper form.' : 'Concentration preflight rejected; quantity was not copied.'}</div>
      </div>}
      <p className="data-footnote">The stop price is only a sizing input. It is not attached to the paper position or monitored as an automatic stop. This calculator excludes slippage, commission, gaps and financing.</p>
      <div className="data-controls">
        <label>Forex pair<select value={symbol} onChange={e => { setSymbol(e.target.value); setSizeResult(null); setQuantity('') }}>{['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD'].map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Direction<select value={side} onChange={e => { setSide(e.target.value as 'LONG' | 'SHORT'); setSizeResult(null); setQuantity('') }}><option value="LONG">LONG / Buy</option><option value="SHORT">SHORT / Sell</option></select></label>
        <label>Quantity (base units)<input type="number" min="1" step="1" placeholder="Required" value={quantity} onChange={e => setQuantity(e.target.value)} /></label>
        <label>Slippage (bps per side)<input type="number" min="0" step="0.1" placeholder="Required; 0 allowed" value={slippage} onChange={e => setSlippage(e.target.value)} /></label>
        <label>Commission (bps per side)<input type="number" min="0" step="0.1" placeholder="Required; 0 allowed" value={commission} onChange={e => setCommission(e.target.value)} /></label>
        <button className="primary" onClick={() => void openPosition()} disabled={busy || !canOpen || !quantity || Number(quantity) <= 0 || slippage.trim() === '' || commission.trim() === ''}>Open simulated position</button>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh paper state</button>
      </div>
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Paper orders</span><b>{state?.orders.length ?? 0}</b></div>
        <div className="data-kpi"><span>Open positions</span><b>{state?.positions.filter(p => ['OPEN', 'PROTECTED', 'PARTIALLY_CLOSED'].includes(p.status)).length ?? 0}</b></div>
        <div className="data-kpi"><span>Recorded fills</span><b>{state?.fills.length ?? 0}</b></div>
        <div className="data-kpi"><span>Live execution</span><b>DISABLED</b></div>
      </div>
      <div className="table-wrap">
        <table><thead><tr><th>Pair</th><th>Broker source</th><th>Side</th><th>Base units</th><th>Entry</th><th>Status</th><th>Net P&amp;L (quote ccy)</th><th>Action</th></tr></thead>
          <tbody>{(state?.positions ?? []).map(position => <tr key={position.position_id}>
            <td><b>{position.symbol}</b></td><td>{position.broker_label}</td><td>{position.side}</td><td>{position.quantity_units.toLocaleString()}</td>
            <td>{position.entry_price.toFixed(6)}</td><td>{position.status}</td>
            <td>{position.net_pnl == null ? '—' : position.net_pnl.toFixed(4)}</td>
            <td>{['OPEN', 'PROTECTED', 'PARTIALLY_CLOSED'].includes(position.status) ? <button className="small-button" disabled={busy || !readiness?.adapter_connected || readiness.broker_label !== position.broker_label} onClick={() => void closePosition(position)}>Close paper position</button> : '—'}</td>
          </tr>)}</tbody>
        </table>
        {!state?.positions.length && <div className="empty"><b>No simulated positions</b><span>Connect MT5, start recording and wait for a fresh valid quote before opening a simulated position.</span></div>}
      </div>
      <div className="panel-head" style={{ marginTop: 18 }}>
        <div><div className="eyebrow">AUDIT TRAIL</div><h2>Recent simulated fills</h2></div>
        <span className="muted">Latest {state?.fills.length ?? 0}</span>
      </div>
      <div className="table-wrap">
        <table><thead><tr><th>Recorded at (UTC)</th><th>Fill</th><th>Pair</th><th>Broker source</th><th>Side</th><th>Base units</th><th>Price</th><th>Commission</th><th>Quote age</th><th>Net P&amp;L</th></tr></thead>
          <tbody>{(state?.fills ?? []).map(fill => <tr key={fill.fill_id}>
            <td>{utc(fill.created_at)}</td><td>{fill.fill_type}</td><td><b>{fill.symbol}</b></td><td>{fill.broker_label}</td><td>{fill.side}</td>
            <td>{fill.quantity_units.toLocaleString()}</td><td>{fill.fill_price.toFixed(6)}</td><td>{fill.commission.toFixed(4)}</td>
            <td>{fill.quote_age_seconds.toFixed(1)} s</td><td>{fill.net_pnl == null ? '—' : fill.net_pnl.toFixed(4)}</td>
          </tr>)}</tbody>
        </table>
        {!state?.fills.length && <div className="empty"><b>No paper fills yet</b><span>Simulated entry and exit fills will appear here with their quote timestamps and costs.</span></div>}
      </div>
      <p className="data-footnote">Quantity is base-currency units, not broker lots. P&amp;L is in the pair's quote currency. LONG entry fills at ask; SHORT entry at bid. LONG exit fills at bid; SHORT exit at ask. Slippage and commission are user-supplied per side. Margin, financing, partial fills, liquidity impact and broker execution are not modelled.</p>
    </section>
  )
}
