import { useState } from 'react'
import { api } from './api'

const PAIRS = ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD']
const TIMEFRAMES = ['1m', '5m', '15m', '1h', '4h', '1d']

type ValidationResult = any

function ResearchValidationPanel() {
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState('1h')
  const [strategy, setStrategy] = useState('ema_trend')
  const [startDate, setStartDate] = useState('2024-01-15')
  const [endDate, setEndDate] = useState('2024-03-15')
  const [cost, setCost] = useState('0.5')
  const [slippage, setSlippage] = useState('0.5')
  const [folds, setFolds] = useState('5')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<ValidationResult | null>(null)
  const [kind, setKind] = useState<'cost' | 'walk' | null>(null)

  const run = async (mode: 'cost' | 'walk') => {
    setBusy(true); setError(''); setResult(null); setKind(mode)
    try {
      const endpoint = mode === 'cost' ? '/research-validation/cost-sensitivity' : '/research-validation/walk-forward'
      const body: any = {
        symbol, timeframe, strategy_id: strategy,
        start_date: startDate, end_date: endDate,
        initial_equity: 10000,
        cost_bps_per_side: Number(cost),
        slippage_bps_per_side: Number(slippage),
        position_fraction: 0.1,
        provider_id: 'dukascopy_s3',
      }
      if (mode === 'walk') body.folds = Number(folds)
      setResult(await api(endpoint, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      }))
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  return (
    <section className="panel">
      <div className="panel-head"><div><div className="eyebrow">BUILDS 2.1.0–2.2.0 / RESEARCH VALIDATION</div><h2>Cost sensitivity and walk-forward lab</h2><small className="data-footnote">Uses provider-scoped tick-derived bid/ask bars only</small></div></div>
      {error && <div className="data-message data-error">{error}</div>}
      <div className="nx-toolbar">
        <label>Pair<select value={symbol} onChange={event => setSymbol(event.target.value)}>{PAIRS.map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Timeframe<select value={timeframe} onChange={event => setTimeframe(event.target.value)}>{TIMEFRAMES.map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Strategy<select value={strategy} onChange={event => setStrategy(event.target.value)}><option value="ema_trend">EMA trend</option><option value="rsi_reversion">RSI reversion</option></select></label>
      </div>
      <div className="nx-toolbar">
        <label>Start date<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)} /></label>
        <label>End date<input type="date" value={endDate} onChange={event => setEndDate(event.target.value)} /></label>
        <label>Commission (bps/side)<input type="number" min="0" max="333.3" step="0.1" value={cost} onChange={event => setCost(event.target.value)} /></label>
        <label>Slippage (bps/side)<input type="number" min="0" max="333.3" step="0.1" value={slippage} onChange={event => setSlippage(event.target.value)} /></label>
      </div>
      <div className="nx-toolbar">
        <label>Walk-forward folds<select value={folds} onChange={event => setFolds(event.target.value)}>{['3','4','5'].map(value => <option key={value}>{value}</option>)}</select></label>
        <button className="secondary" onClick={() => void run('cost')} disabled={busy}>{busy && kind === 'cost' ? 'Running…' : 'Run cost sensitivity'}</button>
        <button className="primary" onClick={() => void run('walk')} disabled={busy}>{busy && kind === 'walk' ? 'Running…' : 'Run walk-forward validation'}</button>
      </div>
      <p className="data-footnote">Cost sensitivity holds the archived bars and signals fixed while scaling commission and adverse slippage to 1x, 2x and 3x. Walk-forward uses expanding chronological prefixes and independent validation/OOS windows. It does not fit or optimize parameters.</p>
      {result && kind === 'cost' && <div className="nx-panel">
        <div className="eyebrow">COST-STRESS COMPARISON</div>
        <div className="table-wrap"><table><thead><tr><th>Scenario</th><th>Trades</th><th>Net return</th><th>Max drawdown</th><th>Profit factor</th><th>Commission</th></tr></thead><tbody>
          {(result.comparison ?? []).map((item: any) => <tr key={item.scenario}><td>{item.scenario}</td><td>{item.trades}</td><td>{Number(item.net_return_pct).toFixed(3)}%</td><td>{Number(item.max_drawdown_pct).toFixed(3)}%</td><td>{item.profit_factor ?? '—'}</td><td>{Number(item.total_commission).toFixed(2)}</td></tr>)}
        </tbody></table></div>
        <p className="data-footnote">A useful robustness check, not a forecast. Bid/ask spread is already included in price-side fills; commission is an additional cost.</p>
      </div>}
      {result && kind === 'walk' && <div className="nx-panel">
        <div className="eyebrow">OUT-OF-SAMPLE SUMMARY</div>
        <div className="data-kpis data-kpis-compact">
          <div className="data-kpi"><span>OOS windows</span><b>{result.out_of_sample_summary.test_windows}</b></div>
          <div className="data-kpi"><span>OOS trades</span><b>{result.out_of_sample_summary.total_trades}</b></div>
          <div className="data-kpi"><span>Average window return</span><b>{Number(result.out_of_sample_summary.average_window_net_return_pct).toFixed(3)}%</b></div>
          <div className="data-kpi"><span>Worst window drawdown</span><b>{Number(result.out_of_sample_summary.worst_window_drawdown_pct).toFixed(3)}%</b></div>
        </div>
        <div className="table-wrap"><table><thead><tr><th>Fold</th><th>Train return</th><th>Validation return</th><th>OOS return</th><th>OOS trades</th><th>OOS drawdown</th></tr></thead><tbody>
          {(result.folds ?? []).map((fold: any) => <tr key={fold.fold}><td>{fold.fold}</td><td>{Number(fold.train.net_return_pct).toFixed(3)}%</td><td>{Number(fold.validation.net_return_pct).toFixed(3)}%</td><td>{Number(fold.out_of_sample.net_return_pct).toFixed(3)}%</td><td>{fold.out_of_sample.trades}</td><td>{Number(fold.out_of_sample.max_drawdown_pct).toFixed(3)}%</td></tr>)}
        </tbody></table></div>
        <p className="data-footnote">{result.interpretation} Run ID: {result.run_id}. Dataset SHA-256: {result.dataset_sha256}</p>
      </div>}
    </section>
  )
}

export default ResearchValidationPanel
