import { useEffect, useState } from 'react'
import { api } from './api'

type Candidate = {
  candidate_id: string
  rank?: number
  symbol: string
  timeframe: string
  strategy_id: string
  direction: 'LONG' | 'SHORT'
  signal_strength: number
  regime: string
  reason: string
  status: string
  execution: string
}
type IntelligenceItem = {
  symbol: string
  broker_label: string | null
  data_state: string
  block_reason: string | null
  last_bar_age_seconds: number | null
  features: {
    status: string
    bar_count: number
    rsi14?: number | null
    atr14_bps?: number | null
    realized_volatility_20_bps?: number | null
    mean_spread_bps?: number | null
    trend_efficiency_20?: number | null
    return_5_bps?: number | null
    return_20_bps?: number | null
  }
  regime: { regime: string; rule_strength: number | null; explanation: string }
  candidates: Candidate[]
}
type Snapshot = {
  timeframe: string
  computed_at: string
  source_provider_id: string | null
  source_broker_label: string | null
  active_adapter_connected: boolean
  minimum_bars_required: number
  candidate_count: number
  ranking_basis: string
  items: IntelligenceItem[]
  ranked_candidates: Candidate[]
  live_trading_enabled: boolean
}

const number = (value: number | null | undefined, digits = 2) =>
  value == null || !Number.isFinite(value) ? '—' : value.toFixed(digits)
const utc = (value: string) => new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' })

export default function LiveIntelligencePanel() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [timeframe, setTimeframe] = useState('1m')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const refresh = async () => {
    try {
      const result = await api<Snapshot>(`/live-market/intelligence/snapshot?timeframe=${timeframe}`)
      setSnapshot(result)
      setError('')
    } catch (reason) {
      setSnapshot(null)
      setError((reason as Error).message)
    }
  }

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 10000)
    return () => window.clearInterval(timer)
  }, [timeframe])

  const refreshNow = async () => {
    setBusy(true)
    try { await refresh() } finally { setBusy(false) }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow">BUILDS 1.5–1.8 / LIVE RESEARCH INTELLIGENCE</div>
          <h2>Market features, regimes and strategy competition</h2>
          <small className="data-footnote">
            {snapshot?.active_adapter_connected && snapshot.source_broker_label ? `Active source: ${snapshot.source_broker_label} · ` : 'No active MT5 connection · '}
            Recorded MT5 quote bars only · no broker orders · no automatic paper orders
          </small>
        </div>
        <span className={`pill ${snapshot?.active_adapter_connected ? 'implemented' : 'research-only'}`}>
          {snapshot?.active_adapter_connected ? 'MT5 CONNECTED' : 'NO ACTIVE FEED'}
        </span>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      <div className="data-controls">
        <label>Research timeframe
          <select value={timeframe} onChange={event => setTimeframe(event.target.value)}>
            {['1m', '5m', '15m', '30m', '1h', '4h', '1d'].map(value => <option key={value}>{value}</option>)}
          </select>
        </label>
        <button className="secondary" onClick={() => void refreshNow()} disabled={busy}>
          {busy ? 'Refreshing…' : 'Refresh intelligence'}
        </button>
      </div>
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>Pairs monitored</span><b>{snapshot?.items.length ?? 0} / 7</b></div>
        <div className="data-kpi"><span>Pairs ready</span><b>{snapshot?.items.filter(item => item.data_state === 'READY').length ?? 0}</b></div>
        <div className="data-kpi"><span>Research candidates</span><b>{snapshot?.candidate_count ?? 0}</b></div>
        <div className="data-kpi"><span>Bars needed per pair</span><b>{snapshot?.minimum_bars_required ?? 50}</b></div>
      </div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Pair</th><th>Data</th><th>Bars</th><th>Regime</th><th>RSI 14</th><th>ATR (bps)</th><th>Realised vol (bps)</th><th>Spread (bps)</th><th>5-bar return (bps)</th><th>Last bar age</th></tr></thead>
          <tbody>{(snapshot?.items ?? []).map(item => <tr key={item.symbol}>
            <td><b>{item.symbol}</b></td>
            <td><span className={`pill ${item.data_state === 'READY' ? 'implemented' : 'research-only'}`}>{item.data_state}</span></td>
            <td>{item.features.bar_count.toLocaleString()}</td>
            <td title={item.regime.explanation}>{item.regime.regime}</td>
            <td>{number(item.features.rsi14, 1)}</td>
            <td>{number(item.features.atr14_bps, 2)}</td>
            <td>{number(item.features.realized_volatility_20_bps, 2)}</td>
            <td>{number(item.features.mean_spread_bps, 2)}</td>
            <td>{number(item.features.return_5_bps, 2)}</td>
            <td>{item.last_bar_age_seconds == null ? '—' : `${number(item.last_bar_age_seconds, 0)} s`}</td>
          </tr>)}</tbody>
        </table>
        {!snapshot?.items.length && <div className="empty"><b>No market feature records yet</b><span>Connect MT5, start the recorder and build completed quote bars.</span></div>}
      </div>
      <div className="panel-head" style={{ marginTop: 18 }}>
        <div><div className="eyebrow">MULTI-STRATEGY RESEARCH / OPPORTUNITY RANKING</div><h2>Research candidate board</h2></div>
        <span className="muted">Latest completed {timeframe} bars</span>
      </div>
      <div className="table-wrap">
        <table><thead><tr><th>Rank</th><th>Pair</th><th>Strategy</th><th>Direction</th><th>Regime</th><th>Rule strength</th><th>Why it qualified</th><th>Execution</th></tr></thead>
          <tbody>{(snapshot?.ranked_candidates ?? []).map(candidate => <tr key={candidate.candidate_id}>
            <td>{candidate.rank}</td><td><b>{candidate.symbol}</b></td><td>{candidate.strategy_id}</td><td>{candidate.direction}</td>
            <td>{candidate.regime}</td><td>{number(candidate.signal_strength, 3)}</td><td>{candidate.reason}</td><td>Not connected</td>
          </tr>)}</tbody>
        </table>
        {!snapshot?.ranked_candidates.length && <div className="empty"><b>No eligible research candidates</b><span>Insufficient/stale live bars or no current strategy rule match. A valid no-candidate result is expected.</span></div>}
      </div>
      <p className="data-footnote">
        Feature definitions: EMA20/50, Wilder RSI14, ATR14, 1/5/20-bar returns, 20-bar realised volatility,
        directional efficiency and mean spread. Regimes are deterministic rule labels, not trained probabilities.
        Candidate strategies are trend continuation, range mean reversion and prior-20-bar breakout; the current
        bar is excluded from the breakout reference range. Ranking uses rule strength only—not expected return,
        probability or profitability. Candidates cannot create or close paper positions.
      </p>
      {snapshot?.computed_at && <p className="data-footnote">Snapshot computed {utc(snapshot.computed_at)} · {snapshot.ranking_basis} · real execution disabled.</p>}
    </section>
  )
}
