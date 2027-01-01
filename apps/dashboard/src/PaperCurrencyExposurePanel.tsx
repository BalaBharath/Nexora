import { useEffect, useState } from 'react'
import { api } from './api'

type Exposure = {
  status: string; complete: boolean; broker_label?: string; open_position_count?: number
  gross_exposure_usd?: number; currency_exposures?: Array<{currency: string; signed_units: number; usd_conversion_rate: number; signed_exposure_usd: number; absolute_exposure_usd: number; conversion_source: {symbol: string; method: string; age_seconds?: number}}>
  errors?: string[]; reason?: string; limitations?: string[]
}

export default function PaperCurrencyExposurePanel() {
  const [data, setData] = useState<Exposure | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const refresh = async () => {
    setBusy(true); setError('')
    try { setData(await api<Exposure>('/risk/currency-exposure')) }
    catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh() }, [])
  return <section className="panel">
    <div className="panel-head"><div><div className="eyebrow">BUILD 2.8.0 / MULTI-CURRENCY EXPOSURE</div><h2>Live-paper currency exposure</h2><small className="data-footnote">Fresh active-broker midpoint marks · USD conversion · read-only</small></div>
      <button className="secondary" onClick={() => void refresh()} disabled={busy}>{busy ? 'Calculating…' : 'Refresh exposure'}</button></div>
    {error && <div className="data-message data-error">{error}</div>}
    {data && <>
      <div className={`data-message ${data.complete ? 'data-success' : 'data-error'}`}>{data.complete ? `Complete snapshot from ${data.broker_label ?? 'active broker'}.` : (data.reason ?? 'Exposure snapshot is incomplete.')}</div>
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Open positions</span><b>{data.open_position_count ?? '—'}</b></div>
        <div className="data-kpi"><span>Gross currency exposure</span><b>{data.gross_exposure_usd == null ? '—' : `$${data.gross_exposure_usd.toLocaleString(undefined, {maximumFractionDigits: 2})}`}</b></div>
        <div className="data-kpi"><span>Calculation</span><b>{data.status}</b></div>
        <div className="data-kpi"><span>Execution</span><b>PAPER ONLY</b></div>
      </div>
      {data.errors?.map(item => <div className="data-message data-error" key={item}>{item}</div>)}
      {data.currency_exposures && <div className="table-wrap"><table><thead><tr><th>Currency</th><th>Signed units</th><th>USD rate</th><th>Signed USD exposure</th><th>Absolute USD exposure</th><th>Conversion source</th></tr></thead>
        <tbody>{data.currency_exposures.map(item => <tr key={item.currency}><td><b>{item.currency}</b></td><td>{item.signed_units.toLocaleString(undefined, {maximumFractionDigits: 4})}</td><td>{item.usd_conversion_rate.toFixed(8)}</td><td>{item.signed_exposure_usd.toLocaleString(undefined, {maximumFractionDigits: 2})}</td><td>{item.absolute_exposure_usd.toLocaleString(undefined, {maximumFractionDigits: 2})}</td><td>{item.conversion_source.symbol} · {item.conversion_source.method}</td></tr>)}</tbody>
      </table></div>}
      {data.limitations?.map(item => <p className="data-footnote" key={item}>{item}</p>)}
    </>}
    <p className="data-footnote">Gross exposure is the sum of the absolute currency legs, so each FX position contributes both sides. It is not account equity, margin usage, VaR or a loss forecast. A missing/stale required quote withholds portfolio totals rather than presenting a misleading partial total.</p>
  </section>
}
