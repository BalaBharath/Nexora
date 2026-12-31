import { useEffect, useState } from 'react'
import { api } from './api'

type Provider = { configured: boolean; authentication: string; coverage: string }
type IntelligenceSummary = {
  total_fact_revisions: number
  by_type: Record<string, number>
  sync_batches: number
  recent_syncs: Array<{ provider_id: string; dataset_type: string; finished_at: string; status: string; records_seen: number; facts_inserted: number }>
  providers: { gdelt: Provider; gdelt_gkg: Provider; fred_alfred: Provider; ecb_and_other_official_sources: Provider }
}
type Fact = {
  fact_id: string; fact_key: string; fact_type: string; scope: string | null
  source_name: string; source_revision: string | null; availability_status: string
  source_available_at: string | null; public_available_at: string | null; published_at?: string | null
  observed_at?: string | null; ingested_at?: string | null
  payload: { headline?: string; event_name?: string; series_title?: string; url?: string; value?: number; observation_date?: string; market_intelligence?: { impact_tier?: string; relevant_pairs?: string[] } }
}

const DEFAULT_QUERY = '"Federal Reserve" OR ECB OR "Bank of England" OR BOJ OR RBA OR "Bank of Canada" OR SNB OR RBNZ OR inflation OR payrolls OR GDP'
const TODAY = new Date().toISOString().slice(0, 10)

function NewsMacroPanel() {
  const [summary, setSummary] = useState<IntelligenceSummary | null>(null)
  const [facts, setFacts] = useState<Fact[]>([])
  const [query, setQuery] = useState(DEFAULT_QUERY)
  const [maxRecords, setMaxRecords] = useState('100')
  const [gdeltStart, setGdeltStart] = useState('')
  const [gdeltEnd, setGdeltEnd] = useState('')
  const [seriesId, setSeriesId] = useState('CPIAUCSL')
  const [observationStart, setObservationStart] = useState('2015-01-01')
  const [observationEnd, setObservationEnd] = useState(TODAY)
  const [calendarFile, setCalendarFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    const [summaryResult, factsResult] = await Promise.all([
      api<IntelligenceSummary>('/intelligence/summary'),
      api<{ items: Fact[] }>('/intelligence/facts?limit=20'),
    ])
    setSummary(summaryResult)
    setFacts(factsResult.items ?? [])
  }

  useEffect(() => { void refresh().catch(err => setError((err as Error).message)) }, [])

  const syncGdelt = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await api<any>('/intelligence/news/gdelt/sync', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, max_records: Number(maxRecords), start_at: gdeltStart ? new Date(gdeltStart).toISOString() : null, end_at: gdeltEnd ? new Date(gdeltEnd).toISOString() : null }),
      })
      setMessage(`GDELT sync complete: ${result.articles_seen} articles seen, ${result.facts_inserted} new facts, ${result.duplicates_ignored} duplicates.`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const syncFred = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await api<any>('/intelligence/macro/fred/sync', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ series_id: seriesId, observation_start: observationStart, observation_end: observationEnd }),
      })
      setMessage(`${result.series_id} synced: ${result.vintage_rows_seen} ALFRED vintage rows, ${result.facts_inserted} facts inserted, ${result.duplicates_ignored} duplicates. ${result.availability_note}`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const importCalendar = async () => {
    if (!calendarFile) { setError('Choose a timestamped economic-calendar CSV.'); return }
    setBusy(true); setError(''); setMessage('')
    try {
      const body = new FormData(); body.append('file', calendarFile)
      const result = await api<any>('/intelligence/calendar/import-csv', { method: 'POST', body })
      setMessage(`Calendar import complete: ${result.rows_received} rows, ${result.facts_inserted} facts inserted, ${result.duplicates_ignored} duplicates. ${result.availability_note}`)
      setCalendarFile(null)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const providers = summary?.providers
  return <section className="panel">
    <div className="panel-head">
      <div><div className="eyebrow">BUILD 0.9.0 / NEWS & MACRO INTELLIGENCE</div><h2>News and macro intelligence</h2><small className="data-footnote">Historical event archive · currency relevance · revision-aware macro facts · point-in-time replay inputs</small></div>
      <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh</button>
    </div>
    {error && <div className="data-message data-error">{error}</div>}
    {message && <div className="data-message data-success">{message}</div>}
    <div className="data-kpis data-kpis-compact">
      <div className="data-kpi"><span>All fact revisions</span><b>{(summary?.total_fact_revisions ?? 0).toLocaleString()}</b></div>
      <div className="data-kpi"><span>News articles</span><b>{(summary?.by_type?.NEWS ?? 0).toLocaleString()}</b></div>
      <div className="data-kpi"><span>Macro observations</span><b>{(summary?.by_type?.MACRO ?? 0).toLocaleString()}</b></div>
      <div className="data-kpi"><span>Economic releases</span><b>{(summary?.by_type?.ECONOMIC_RELEASE ?? 0).toLocaleString()}</b></div>
    </div>

    <div className="nx-grid-2">
      <div className="nx-panel">
        <div className="eyebrow">NEWS CONNECTOR / GDELT DOC 2.0</div><h3>Discover recent Forex-relevant news</h3>
        <p className="data-footnote">No API key required. DOC search covers approximately the latest three months and returns article references, not licensed full-text archives. Older history is available through the bounded GKG 2.1 importer below. Nexora records GDELT's first-seen time as source availability; this is not the publisher's verified publication time.</p>
        <label className="nx-field">Search query<input value={query} onChange={e => setQuery(e.target.value)} maxLength={300} /></label>
        <div className="nx-toolbar">
          <label>Start UTC (optional)<input type="datetime-local" value={gdeltStart} onChange={e => setGdeltStart(e.target.value)} /></label>
          <label>End UTC (optional)<input type="datetime-local" value={gdeltEnd} onChange={e => setGdeltEnd(e.target.value)} /></label>
          <label>Max articles<select value={maxRecords} onChange={e => setMaxRecords(e.target.value)}>{['25','50','100','150','250'].map(x => <option key={x}>{x}</option>)}</select></label>
        </div>
        <button className="primary" onClick={() => void syncGdelt()} disabled={busy || query.trim().length < 3}>Sync recent news</button>
      </div>

      <div className="nx-panel">
        <div className="eyebrow">MACRO CONNECTOR / FRED + ALFRED</div><h3>Import US macro history and vintages</h3>
        <p className="data-footnote">Requires a free FRED API key stored locally as NEXORA_FRED_API_KEY in .env. ALFRED output type 3 supplies new and revised observations. Vintage dates have day-level precision, so Nexora conservatively exposes them at 23:59:59 UTC on that date.</p>
        <div className="data-kpis data-kpis-compact"><div className="data-kpi"><span>FRED API key</span><b>{providers?.fred_alfred?.configured ? 'Configured' : 'Not configured'}</b></div></div>
        <div className="nx-toolbar">
          <label>Series<select value={seriesId} onChange={e => setSeriesId(e.target.value)}>
            <option value="CPIAUCSL">CPIAUCSL — CPI All Urban Consumers</option>
            <option value="CPILFESL">CPILFESL — Core CPI</option>
            <option value="PCEPI">PCEPI — PCE Price Index</option>
            <option value="UNRATE">UNRATE — Unemployment Rate</option>
            <option value="PAYEMS">PAYEMS — Nonfarm Payrolls</option>
            <option value="FEDFUNDS">FEDFUNDS — Federal Funds Rate</option>
            <option value="GDPC1">GDPC1 — Real Gross Domestic Product</option>
          </select></label>
        </div>
        <div className="nx-toolbar">
          <label>Observation start<input type="date" value={observationStart} onChange={e => setObservationStart(e.target.value)} /></label>
          <label>Observation end<input type="date" value={observationEnd} onChange={e => setObservationEnd(e.target.value)} /></label>
        </div>
        <button className="secondary" onClick={() => void syncFred()} disabled={busy || !providers?.fred_alfred?.configured}>Sync FRED/ALFRED history</button>
      </div>
    </div>

    <div className="nx-panel">
      <div className="eyebrow">HISTORICAL NEWS / GDELT GKG 2.1</div><h3>Load older daily news archives</h3>
      <p className="data-footnote">GKG provides historical document metadata, themes, organizations, people, locations and tone. The importer stores only Forex-relevant article metadata and source URLs; it does not download publisher article bodies. A non-zero V2.1DATE is retained as source-reported publication and public-availability time. The GKGRECORDID batch timestamp is provenance only, not source availability or proof Nexora observed the article.</p>
      <p className="data-footnote">Run explicitly from PowerShell in D:\Project - S. Start with a one-day test window, then extend in bounded batches:</p>
      <pre className="code-block"><code>.\.venv\Scripts\python.exe scripts\import-gdelt-gkg.py --start-date 2025-01-01 --end-date 2025-01-01 --plan-only</code></pre>
      <pre className="code-block"><code>.\.venv\Scripts\python.exe scripts\import-gdelt-gkg.py --start-date 2025-01-01 --end-date 2025-01-01</code></pre>
      <p className="data-footnote">Hard limits: 7 dates per run, 50 MB compressed per daily file, 500 MB uncompressed per daily file, 250,000 rows scanned and 1,000 relevant facts stored per day. Original ZIPs are retained under .data\news\gdelt_gkg\raw. No download occurs from this dashboard or at backend startup.</p>
    </div>

    <div className="nx-panel">
      <div className="eyebrow">OTHER CENTRAL BANKS / OFFICIAL CALENDARS</div><h3>Import timestamped release data</h3>
      <p className="data-footnote">Use this for ECB, Bank of England, Bank of Japan, RBA, Bank of Canada, SNB, RBNZ or a licensed calendar export. Include exact source_available_at or public_available_at when verified. Forecast, actual and previous values are stored separately; later releases/revisions must use the next revision number.</p>
      <div className="nx-toolbar"><label>Economic calendar CSV<input type="file" accept=".csv,text/csv" onChange={e => setCalendarFile(e.target.files?.[0] ?? null)} /></label></div>
      <button className="secondary" onClick={() => void importCalendar()} disabled={busy || !calendarFile}>Import timestamped calendar CSV</button>
      <p className="data-footnote">Required columns: event_key,event_name,currency,event_time,source_id,source_name. Optional: published_at,public_available_at,source_available_at,forecast,actual,previous,unit,revision,source_revision. All provided timestamps must include a timezone.</p>
    </div>

    <div className="nx-panel">
      <div className="panel-head"><div><div className="eyebrow">PROVIDER STATUS</div><h3>Connected data sources</h3></div></div>
      <div className="nx-run-row"><div><b>GDELT DOC</b><small>{providers?.gdelt?.coverage ?? 'Recent global news search'}</small></div><strong>{providers?.gdelt?.configured ? 'Available' : 'Unavailable'}</strong></div>
      <div className="nx-run-row"><div><b>GDELT GKG 2.1</b><small>{providers?.gdelt_gkg?.coverage ?? 'Historical daily news archives; explicit bounded CLI import'}</small></div><strong>{providers?.gdelt_gkg?.configured ? 'Available' : 'Unavailable'}</strong></div>
      <div className="nx-run-row"><div><b>FRED / ALFRED</b><small>{providers?.fred_alfred?.coverage ?? 'US macro data and vintages'}</small></div><strong>{providers?.fred_alfred?.configured ? 'Configured' : 'Needs API key'}</strong></div>
      <div className="nx-run-row"><div><b>ECB / other official calendars</b><small>Timestamped CSV import in this release; no inferred publication timestamps</small></div><strong>Import enabled</strong></div>
    </div>

    <div className="nx-panel">
      <div className="panel-head"><div><div className="eyebrow">LATEST ARCHIVED FACTS</div><h3>News and macro records</h3></div><span className="muted">Latest {facts.length}</span></div>
      <div className="table-wrap"><table><thead><tr><th>Type</th><th>Headline / series</th><th>Currency</th><th>Impact</th><th>Provider</th><th>Availability timestamp</th></tr></thead><tbody>
        {facts.map(item => <tr key={item.fact_id}><td>{item.fact_type}</td><td><b>{item.payload.headline ?? item.payload.event_name ?? item.payload.series_title ?? item.fact_key}</b>{item.payload.url && <small><a href={item.payload.url} target="_blank" rel="noreferrer">Open source article</a></small>}</td><td>{item.scope ?? '—'}</td><td>{item.payload.market_intelligence?.impact_tier ?? '—'}</td><td>{item.source_name}</td><td>{item.public_available_at ? `Public: ${new Date(item.public_available_at).toLocaleString()}` : item.source_available_at ? `Source: ${new Date(item.source_available_at).toLocaleString()}` : item.availability_status}</td></tr>)}
      </tbody></table>{!facts.length && <div className="empty"><b>No news or macro records yet</b><span>Run GDELT sync, configure FRED, or import a timestamped calendar CSV.</span></div>}</div>
    </div>
    <p className="data-footnote">The news/macro agent performs deterministic currency routing and impact-tier triage only. It does not infer bullish/bearish direction, forecast returns, or change the existing strategy/risk rules. Historical replay receives only facts visible under its selected point-in-time policy; a current scan receives only facts Nexora has already ingested.</p>
  </section>
}

export default NewsMacroPanel
