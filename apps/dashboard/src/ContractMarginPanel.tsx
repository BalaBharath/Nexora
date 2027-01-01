import { useState } from 'react'
import { post } from './api'

type Estimate = {
  approved: boolean; symbol: string; normalized_lots: number; quantity_units: number
  notional_usd_estimate: number; required_margin_usd_estimate: number
  free_margin_usd_estimate: number; margin_usage_pct_estimate: number
  reasons: string[]; assumption_scope: string
}

function ContractMarginPanel() {
  const [symbol, setSymbol] = useState('EURUSD')
  const [lots, setLots] = useState('0.10')
  const [contractSize, setContractSize] = useState('100000')
  const [minimumLots, setMinimumLots] = useState('0.01')
  const [lotStep, setLotStep] = useState('0.01')
  const [leverage, setLeverage] = useState('30')
  const [price, setPrice] = useState('1.10')
  const [quoteRate, setQuoteRate] = useState('1')
  const [equity, setEquity] = useState('10000')
  const [usedMargin, setUsedMargin] = useState('0')
  const [ceiling, setCeiling] = useState('50')
  const [result, setResult] = useState<Estimate | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const calculate = async () => {
    setBusy(true); setError(''); setResult(null)
    try {
      const estimate = await post('/risk/contract-margin/calculate', {
        symbol, lots: Number(lots), contract_size_units: Number(contractSize),
        minimum_lots: Number(minimumLots), lot_step: Number(lotStep),
        leverage: Number(leverage), reference_price: Number(price),
        quote_to_usd_rate: Number(quoteRate), account_equity_usd: Number(equity),
        existing_margin_used_usd: Number(usedMargin), max_margin_usage_pct: Number(ceiling),
      }) as Estimate
      setResult(estimate)
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }
  const fields: [string, string, (value: string) => void][] = [
    ['Lots', lots, setLots], ['Contract size (base units / lot)', contractSize, setContractSize],
    ['Minimum lots', minimumLots, setMinimumLots], ['Lot step', lotStep, setLotStep],
    ['Leverage (e.g. 30 = 1:30)', leverage, setLeverage], ['Reference entry price (ask for long / bid for short)', price, setPrice],
    ['Quote currency → USD rate', quoteRate, setQuoteRate], ['Manual account equity (USD)', equity, setEquity],
    ['Existing margin used (USD)', usedMargin, setUsedMargin], ['Maximum margin usage (%)', ceiling, setCeiling],
  ]
  return <section className="panel">
    <div className="panel-head"><div><div className="eyebrow">BUILD 3.3.0 · OFFLINE CONTRACT MODEL</div><h2>Contract volume &amp; margin estimator</h2><small className="data-footnote">Enter the specifications from your broker’s instrument contract page. Nexora does not fetch broker account or contract metadata.</small></div></div>
    {error && <div className="data-message data-error">{error}</div>}
    <div className="data-controls"><label>Forex pair<select value={symbol} onChange={event => setSymbol(event.target.value)}>{['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD'].map(value => <option key={value}>{value}</option>)}</select></label></div>
    <div className="data-controls">{fields.map(([label, value, setter]) => <label key={label}>{label}<input type="number" min="0" step="any" value={value} onChange={event => setter(event.target.value)} /></label>)}</div>
    <button className="primary" onClick={() => void calculate()} disabled={busy}>Calculate offline estimate</button>
    {result && <>
      <div className="quality-banner"><div><span>Preflight</span><b className={`quality-state ${result.approved ? 'valid' : 'invalid'}`}>{result.approved ? 'WITHIN ASSUMPTIONS' : 'REJECTED'}</b></div>
        <div><span>Normalized volume</span><b>{result.normalized_lots.toFixed(4)} lots</b></div>
        <div><span>Required margin</span><b>${result.required_margin_usd_estimate.toFixed(2)}</b></div>
        <div><span>Estimated free margin</span><b>${result.free_margin_usd_estimate.toFixed(2)}</b></div>
      </div>
      <div className="data-kpis data-kpis-compact"><div className="data-kpi"><span>Base quantity</span><b>{result.quantity_units.toLocaleString()}</b></div><div className="data-kpi"><span>USD notional estimate</span><b>${result.notional_usd_estimate.toFixed(2)}</b></div><div className="data-kpi"><span>Margin usage</span><b>{result.margin_usage_pct_estimate.toFixed(2)}%</b></div></div>
      <ul>{result.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
      <p className="data-footnote">{result.assumption_scope} This calculator creates no order and reads no MT5 account balance.</p>
    </>}
  </section>
}

export default ContractMarginPanel
