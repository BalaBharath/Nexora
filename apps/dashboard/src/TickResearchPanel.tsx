import { useEffect, useState } from 'react'
import { api } from './api'

type TickBarCoverageItem = {
  symbol: string
  timeframe: string
  days_with_bars: number
  bar_count: number
  tick_count: number
  failed_days: number
  first_date: string | null
  last_date: string | null
}

type TickBarCoverage = {
  aggregation_version: string
  items: TickBarCoverageItem[]
  summary: {
    datasets_with_bars: number
    days_with_bars: number
    bar_count: number
    tick_count: number
    failed_days: number
  }
}

function TickResearchPanel() {
  const [coverage, setCoverage] = useState<TickBarCoverage | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const refresh = async () => {
    setBusy(true)
    setError('')
    try {
      const result = await api<TickBarCoverage>('/tick-research/coverage')
      setCoverage(result)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => { void refresh() }, [])

  const rows = (coverage?.items ?? []).filter(item => item.bar_count > 0 || item.failed_days > 0)
  const summary = coverage?.summary

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow">TICK RESEARCH / BUILD 0.7.0</div>
          <h2>Tick-derived research bars</h2>
          <small className="data-footnote">UTC buckets · bid / ask / mid / spread OHLC · {coverage?.aggregation_version ?? 'aggregation not built'}</small>
        </div>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>{busy ? 'Refreshing…' : 'Refresh'}</button>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Datasets with bars</span><b>{summary?.datasets_with_bars ?? 0}</b></div>
        <div className="data-kpi"><span>Derived bars</span><b>{Number(summary?.bar_count ?? 0).toLocaleString()}</b></div>
        <div className="data-kpi"><span>Source ticks aggregated</span><b>{Number(summary?.tick_count ?? 0).toLocaleString()}</b></div>
        <div className="data-kpi"><span>Failed days</span><b>{summary?.failed_days ?? 0}</b></div>
      </div>
      {rows.length > 0 ? (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Pair</th><th>Timeframe</th><th>Days</th><th>Bars</th><th>Ticks</th><th>First date</th><th>Last date</th><th>Failed</th></tr></thead>
            <tbody>{rows.map(item => (
              <tr key={`${item.symbol}-${item.timeframe}`}>
                <td><b>{item.symbol}</b></td><td>{item.timeframe}</td>
                <td>{item.days_with_bars.toLocaleString()}</td><td>{item.bar_count.toLocaleString()}</td>
                <td>{item.tick_count.toLocaleString()}</td><td>{item.first_date ?? '—'}</td>
                <td>{item.last_date ?? '—'}</td><td>{item.failed_days}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : (
        <div className="empty"><b>No tick-derived bars yet</b><span>Build them from the local normalized tick archive with scripts\build-forex-tick-bars.py.</span></div>
      )}
      <p className="data-footnote">Derived bars use validated archived quotes only. Aggregated quote-volume fields remain source quote amounts, not traded volume. This panel does not connect to a provider.</p>
    </section>
  )
}

export default TickResearchPanel
