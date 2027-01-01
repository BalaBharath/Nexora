import { useEffect, useState } from 'react'
import { api, post } from './api'

type Provider = {
  provider_id: string
  display_name: string
  role: string
  state: string
  configured: boolean
  connection_tested: boolean | null
  data_received: boolean
  credentials_verified: boolean | null
  next_action: string
  limitations: string
}
type ProviderResponse = {
  generated_at: string
  providers: Provider[]
  interpretation: string
  safety: {
    network_requests: number
    provider_connections_attempted: number
    historical_downloads: number
    archive_writes: number
    secrets_returned: boolean
    broker_orders_sent: number
    live_trading_enabled: boolean
  }
}
type Plan = {
  plan_id: string
  status: string
  history: { start_date_inclusive: string; end_date_inclusive: string }
  development_period: { label: string; start_date_inclusive: string; end_date_inclusive: string; end_date_exclusive: string }
  out_of_sample_period: { label: string; start_date_inclusive: string; end_date_inclusive: string; end_date_exclusive: string }
  required_market_scope: { symbols: string[]; timeframes: string[]; symbol_timeframe_series_required: number }
  next_gates: string[]
}
type Confluence = {
  status: string
  timeframes?: string[]
  candidate_count?: number
  confluent_count?: number
  items?: Array<{
    symbol: string
    strategy_id: string
    direction: string
    support_count: number
    supporting_timeframes: string[]
    decision: string
    decision_reason: string
  }>
  reason?: string
  safety?: { paper_orders_created: number; broker_orders_sent: number; live_trading_enabled: boolean }
}

const yesNo = (value: boolean | null) => value === null ? '—' : value ? 'Yes' : 'No'

export default function ResearchProtocolPanel() {
  const [providers, setProviders] = useState<ProviderResponse | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [confluence, setConfluence] = useState<Confluence | null>(null)
  const [startDate, setStartDate] = useState('2022-01-01')
  const [endDate, setEndDate] = useState('2026-12-31')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const loadProviders = async () => {
    try {
      const response = await api<ProviderResponse>('/research-protocol/provider-readiness')
      setProviders(response)
      setError('')
    } catch (reason) {
      setError((reason as Error).message)
    }
  }

  useEffect(() => { void loadProviders() }, [])

  const createPlan = async () => {
    setBusy(true)
    setError('')
    setPlan(null)
    try {
      const query = new URLSearchParams({ start_date: startDate, end_date: endDate })
      const response = await api<Plan>(`/research-protocol/five-year-plan?${query.toString()}`)
      setPlan(response)
    } catch (reason) {
      setError((reason as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const evaluateConfluence = async () => {
    setBusy(true)
    setError('')
    setConfluence(null)
    try {
      const response = await post('/research-protocol/multi-timeframe-confluence', {
        timeframes: ['5m', '15m', '1h', '4h'],
        maximum_spread_bps: 5,
      }) as Confluence
      setConfluence(response)
    } catch (reason) {
      setError((reason as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <section className="nx-panel">
        <div className="nx-panel-title">
          <div><span className="nx-eyebrow">BUILD 5.0.0 / CHRONOLOGICAL VALIDATION</span><h2>Five-year research split</h2></div>
          <span className="nx-muted">Years 1–2 develop · year 3 onward is locked test</span>
        </div>
        <p className="data-footnote">
          This creates the exact date boundaries only. It does not claim that the archive already contains five complete years.
          Data coverage and quality must be audited separately before any strategy result is accepted.
        </p>
        <div className="nx-form-grid">
          <label>History start date<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)} /></label>
          <label>History end date<input type="date" value={endDate} min={startDate} onChange={event => setEndDate(event.target.value)} /></label>
        </div>
        <div className="nx-form-footer">
          <span className="data-footnote">At least five calendar years are required. Period boundaries are inclusive in the display and non-overlapping.</span>
          <button className="nx-primary" onClick={() => void createPlan()} disabled={busy || !startDate || !endDate || startDate > endDate}>
            {busy ? 'Building plan…' : 'Build five-year plan'}
          </button>
        </div>
        {plan && <>
          <div className="nx-inline-stats">
            <span><b>Development · years 1–2</b><strong>{plan.development_period.start_date_inclusive} → {plan.development_period.end_date_inclusive}</strong></span>
            <span><b>Locked test · year 3 onward</b><strong>{plan.out_of_sample_period.start_date_inclusive} → {plan.out_of_sample_period.end_date_inclusive}</strong></span>
          </div>
          <div className="nx-result-grid">
            <div className="nx-metric"><span>Required pairs</span><strong>{plan.required_market_scope.symbols.length} / 7</strong></div>
            <div className="nx-metric"><span>Timeframes</span><strong>{plan.required_market_scope.timeframes.length}</strong></div>
            <div className="nx-metric"><span>Pair/timeframe series</span><strong>{plan.required_market_scope.symbol_timeframe_series_required}</strong></div>
            <div className="nx-metric"><span>Data verified?</span><strong>NOT YET</strong></div>
          </div>
          <div className="data-footnote">Plan ID: {plan.plan_id} · {plan.status}</div>
          <ol className="nx-protocol-steps">{plan.next_gates.map((item, index) => <li key={index}>{item}</li>)}</ol>
        </>}
      </section>

      <section className="nx-panel">
        <div className="nx-panel-title">
          <div><span className="nx-eyebrow">BUILD 4.9.0 / PROVIDER READINESS</span><h2>API and data-source setup</h2></div>
          <button className="nx-secondary" onClick={() => void loadProviders()} disabled={busy}>Refresh setup status</button>
        </div>
        <p className="data-footnote">{providers?.interpretation || 'Checking local provider settings…'}</p>
        <div className="nx-table-wrap">
          <table>
            <thead><tr><th>Provider</th><th>Purpose</th><th>Local setup</th><th>Connection tested?</th><th>Credentials verified?</th><th>Data received?</th><th>Next action</th></tr></thead>
            <tbody>{(providers?.providers || []).map(provider => <tr key={provider.provider_id}>
              <td><b>{provider.display_name}</b><small>{provider.provider_id}</small></td>
              <td>{provider.role}</td>
              <td>{provider.state}</td>
              <td>{yesNo(provider.connection_tested)}</td>
              <td>{yesNo(provider.credentials_verified)}</td>
              <td>{provider.data_received ? 'Yes' : 'No confirmation'}</td>
              <td title={provider.limitations}>{provider.next_action}</td>
            </tr>)}</tbody>
          </table>
          {!providers?.providers.length && <div className="nx-empty"><b>Provider status unavailable</b><small>Start the API and refresh this panel.</small></div>}
        </div>
        {providers?.generated_at && <p className="data-footnote">
          Local configuration snapshot · network calls {providers.safety.network_requests} · downloads {providers.safety.historical_downloads} · archive writes {providers.safety.archive_writes} · secrets returned {String(providers.safety.secrets_returned)} · real execution disabled.
        </p>}
      </section>

      <section className="nx-panel">
        <div className="nx-panel-title">
          <div><span className="nx-eyebrow">BUILD 5.1.0 / MULTI-TIMEFRAME COUNCIL</span><h2>Live opportunity confluence</h2></div>
          <span className="nx-muted">Research-only · 5m / 15m / 1h / 4h</span>
        </div>
        <p className="data-footnote">
          A candidate must pass the existing rule council on at least two selected timeframes, including a higher timeframe.
          Different provider/broker streams are never combined. A confluence result only qualifies a candidate for separate
          portfolio-risk review; it does not create a paper order.
        </p>
        <button className="nx-secondary" onClick={() => void evaluateConfluence()} disabled={busy}>
          {busy ? 'Evaluating…' : 'Evaluate live confluence'}
        </button>
        {confluence && <>
          <div className="data-kpis data-kpis-compact">
            <div className="data-kpi"><span>Status</span><b>{confluence.status}</b></div>
            <div className="data-kpi"><span>Candidates</span><b>{confluence.candidate_count ?? 0}</b></div>
            <div className="data-kpi"><span>Confluent</span><b>{confluence.confluent_count ?? 0}</b></div>
            <div className="data-kpi"><span>Paper orders created</span><b>{confluence.safety?.paper_orders_created ?? 0}</b></div>
          </div>
          {confluence.reason && <p className="data-footnote">{confluence.reason}</p>}
          <div className="nx-table-wrap">
            <table><thead><tr><th>Pair</th><th>Strategy</th><th>Side</th><th>Supporting timeframes</th><th>Decision</th><th>Reason</th></tr></thead>
              <tbody>{(confluence.items || []).map((item, index) => <tr key={`${item.symbol}-${item.strategy_id}-${item.direction}-${index}`}>
                <td><b>{item.symbol}</b></td><td>{item.strategy_id}</td><td>{item.direction}</td>
                <td>{item.supporting_timeframes.join(', ') || '—'}</td><td>{item.decision}</td><td>{item.decision_reason}</td>
              </tr>)}</tbody>
            </table>
          </div>
          <p className="data-footnote">A missing or stale source should result in NO_TRADE / NO_ACTIVE_SOURCE, not a forced signal.</p>
        </>}
      </section>
      {error && <div className="nx-error">{error}</div>}
    </>
  )
}
