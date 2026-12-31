import { useEffect, useState } from 'react'
import { api } from './api'

type Session = {
  session_id: string
  status: string
  created_at: string
  availability_policy: string
  timeframe: string
  symbols: string[]
  result: { steps?: number; no_trade_steps?: number; note?: string }
}

type Summary = {
  facts: number
  bars: number
  sources: string[]
  bar_availability: Record<string, number>
  fact_availability: Record<string, number>
  policies: string[]
}

const PAIRS = ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD']

function PointInTimeReplayPanel() {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [sessions, setSessions] = useState<Session[]>([])
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState('1h')
  const [startAt, setStartAt] = useState('2025-01-01T00:00')
  const [endAt, setEndAt] = useState('2025-01-03T00:00')
  const [policy, setPolicy] = useState('SOURCE_TIMESTAMP_RECONSTRUCTION')
  const [sourceName, setSourceName] = useState('provider_export')
  const [sourceId, setSourceId] = useState('provider_export')
  const [providerId, setProviderId] = useState('dukascopy_s3')
  const [tickStartDate, setTickStartDate] = useState('2025-01-01')
  const [tickEndDate, setTickEndDate] = useState('2025-01-03')
  const [sourceDelaySeconds, setSourceDelaySeconds] = useState('1')
  const [file, setFile] = useState<File | null>(null)
  const [factKey, setFactKey] = useState('')
  const [factType, setFactType] = useState('NEWS')
  const [factScope, setFactScope] = useState('USD')
  const [factEventTime, setFactEventTime] = useState('')
  const [factPublishedAt, setFactPublishedAt] = useState('')
  const [factPublicAt, setFactPublicAt] = useState('')
  const [factSourceAt, setFactSourceAt] = useState('')
  const [factSourceId, setFactSourceId] = useState('manual_source')
  const [factSourceName, setFactSourceName] = useState('manual_source')
  const [factRevision, setFactRevision] = useState('1')
  const [factPayload, setFactPayload] = useState('{\n  "headline": ""\n}')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [lastResult, setLastResult] = useState<any>(null)

  const refresh = async () => {
    const [summaryResult, sessionResult] = await Promise.all([
      api<Summary>('/point-in-time/summary'), api<{ items: Session[] }>('/replay/sessions?limit=15'),
    ])
    setSummary(summaryResult)
    setSessions(sessionResult.items ?? [])
  }

  useEffect(() => { void refresh().catch(err => setError((err as Error).message)) }, [])

  const uploadBars = async () => {
    if (!file) { setError('Choose a point-in-time CSV first.'); return }
    setBusy(true); setError(''); setMessage('')
    try {
      const body = new FormData()
      body.append('file', file)
      const query = new URLSearchParams({ symbol, timeframe, source_id: sourceId, source_name: sourceName })
      const result = await api(`/point-in-time/bars/import-csv?${query.toString()}`, { method: 'POST', body })
      setMessage(`${result.rows_inserted} point-in-time bars stored; ${result.duplicates_ignored} duplicate rows ignored.`)
      setFile(null)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const importTickArchive = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const query = new URLSearchParams({
        symbol, timeframe, start_date: tickStartDate, end_date: tickEndDate,
        provider_id: providerId, source_delay_seconds: sourceDelaySeconds,
      })
      const result = await api(`/point-in-time/bars/import-tick-archive?${query.toString()}`, { method: 'POST' })
      setMessage(`${result.rows_inserted} tick-derived mid bars imported into the temporal archive; ${result.duplicates_ignored} duplicates ignored.`)
      setSourceName(providerId)
      setSourceId(`${providerId}:mid`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const createFact = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const toUtc = (value: string) => value ? new Date(value).toISOString() : null
      const payload = JSON.parse(factPayload || '{}')
      const result = await api('/point-in-time/facts', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          fact_key: factKey, fact_type: factType, scope: factScope || null,
          event_time: toUtc(factEventTime), published_at: toUtc(factPublishedAt),
          public_available_at: toUtc(factPublicAt), source_available_at: toUtc(factSourceAt),
          source_id: factSourceId, source_name: factSourceName, source_revision: null,
          revision: Number(factRevision), payload,
        }),
      })
      setMessage(`Fact ${result.fact_id} stored (${result.availability_status}).`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const runReplay = async () => {
    setBusy(true); setError(''); setMessage(''); setLastResult(null)
    try {
      const result = await api('/replay/run', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbols: [symbol], timeframe,
          start_at: new Date(startAt).toISOString(), end_at: new Date(endAt).toISOString(),
          availability_policy: policy, source_name: sourceName || null,
          estimated_cost_bps: 4, max_steps: 1000,
        }),
      })
      setLastResult(result)
      setMessage(`Replay completed: ${result.steps} chronological decision points.`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  return <section className="panel">
    <div className="panel-head"><div><div className="eyebrow">BUILD 0.8.0 / TEMPORAL DATA</div><h2>Point-in-time replay</h2><small className="data-footnote">Same strategy and risk orchestration · simulated UTC clock · immutable snapshot IDs</small></div><button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh</button></div>
    <div className="data-kpis data-kpis-compact">
      <div className="data-kpi"><span>Temporal bars</span><b>{(summary?.bars ?? 0).toLocaleString()}</b></div>
      <div className="data-kpi"><span>Archived facts</span><b>{(summary?.facts ?? 0).toLocaleString()}</b></div>
      <div className="data-kpi"><span>Provider archives</span><b>{summary?.sources.length ?? 0}</b></div>
      <div className="data-kpi"><span>Legacy data in strict replay</span><b>NO</b></div>
    </div>
    {error && <div className="data-message data-error">{error}</div>}
    {message && <div className="data-message data-success">{message}</div>}
    <div className="nx-panel">
      <div className="eyebrow">0 / ARCHIVE TIMESTAMPED FACTS</div><h3>News, macro and market events</h3>
      <p className="data-footnote">Event time is when it happened; published/public/source availability times control when it becomes visible. Leave availability blank only when it is genuinely unknown; strict replay excludes it. Revisions are append-only.</p>
      <div className="nx-toolbar">
        <label>Fact key<input value={factKey} onChange={e => setFactKey(e.target.value)} placeholder="e.g. US_CPI_2025_01" /></label>
        <label>Type<select value={factType} onChange={e => setFactType(e.target.value)}>{['NEWS','MACRO','MARKET_EVENT','ECONOMIC_RELEASE','OTHER'].map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Scope<input value={factScope} onChange={e => setFactScope(e.target.value)} placeholder="USD, EURUSD or blank" /></label>
      </div>
      <div className="nx-toolbar">
        <label>Event time (local)<input type="datetime-local" value={factEventTime} onChange={e => setFactEventTime(e.target.value)} /></label>
        <label>Published at (local)<input type="datetime-local" value={factPublishedAt} onChange={e => setFactPublishedAt(e.target.value)} /></label>
        <label>Public available at (local)<input type="datetime-local" value={factPublicAt} onChange={e => setFactPublicAt(e.target.value)} /></label>
        <label>Source available at (local)<input type="datetime-local" value={factSourceAt} onChange={e => setFactSourceAt(e.target.value)} /></label>
      </div>
      <div className="nx-toolbar">
        <label>Source ID<input value={factSourceId} onChange={e => setFactSourceId(e.target.value)} /></label>
        <label>Source name<input value={factSourceName} onChange={e => setFactSourceName(e.target.value)} /></label>
        <label>Revision<input type="number" min="1" value={factRevision} onChange={e => setFactRevision(e.target.value)} /></label>
      </div>
      <label className="nx-field">Fact payload (JSON)<textarea rows={3} value={factPayload} onChange={e => setFactPayload(e.target.value)} /></label>
      <button className="secondary" onClick={() => void createFact()} disabled={busy || !factKey.trim() || !factEventTime || !factSourceId.trim() || !factSourceName.trim()}>Store immutable fact revision</button>
    </div>
    <div className="nx-grid-2">
      <div className="nx-panel">
        <div className="eyebrow">1 / LOAD TEMPORAL BARS</div><h3>Import a provider export</h3>
        <p className="data-footnote">CSV columns: timestamp,bar_close_time,open,high,low,close. Add source_available_at for source-time reconstruction and/or public_available_at for public-information replay. Nexora records observed_at during this import.</p>
        <div className="nx-toolbar">
          <label>Pair<select value={symbol} onChange={e => setSymbol(e.target.value)}>{PAIRS.map(x => <option key={x}>{x}</option>)}</select></label>
          <label>Timeframe<select value={timeframe} onChange={e => setTimeframe(e.target.value)}>{['1m','5m','15m','1h','4h','1d'].map(x => <option key={x}>{x}</option>)}</select></label>
        </div>
        <div className="nx-toolbar">
          <label>Source name<input value={sourceName} onChange={e => setSourceName(e.target.value)} /></label>
          <label>Source ID<input value={sourceId} onChange={e => setSourceId(e.target.value)} /></label>
        </div>
        <input type="file" accept=".csv,text/csv" onChange={e => setFile(e.target.files?.[0] ?? null)} />
        <button className="secondary" onClick={() => void uploadBars()} disabled={busy || !file}>Import point-in-time CSV</button>
        <div className="eyebrow">OR USE THE LOCAL BUILD 0.7 TICK ARCHIVE</div>
        <p className="data-footnote">No network request is made. Mid-price bars are copied from the selected local provider archive. Their reconstructed availability is bar close plus the delay below; Nexora observed time is still recorded at import.</p>
        <div className="nx-toolbar">
          <label>Tick provider ID<input value={providerId} onChange={e => setProviderId(e.target.value)} /></label>
          <label>Source delay (seconds)<input type="number" min="0" max="3600" step="0.1" value={sourceDelaySeconds} onChange={e => setSourceDelaySeconds(e.target.value)} /></label>
        </div>
        <div className="nx-toolbar">
          <label>Tick archive start<input type="date" value={tickStartDate} onChange={e => setTickStartDate(e.target.value)} /></label>
          <label>Tick archive end<input type="date" value={tickEndDate} onChange={e => setTickEndDate(e.target.value)} /></label>
        </div>
        <button className="secondary" onClick={() => void importTickArchive()} disabled={busy}>Import local tick-derived bars</button>
      </div>
      <div className="nx-panel">
        <div className="eyebrow">2 / REPLAY CHRONOLOGICALLY</div><h3>Historical decision run</h3>
        <div className="nx-toolbar">
          <label>Start (local input, stored UTC)<input type="datetime-local" value={startAt} onChange={e => setStartAt(e.target.value)} /></label>
          <label>End (local input, stored UTC)<input type="datetime-local" value={endAt} onChange={e => setEndAt(e.target.value)} /></label>
        </div>
        <label className="nx-field">Availability policy<select value={policy} onChange={e => setPolicy(e.target.value)}>
          <option value="SOURCE_TIMESTAMP_RECONSTRUCTION">Source timestamp reconstruction</option>
          <option value="PUBLIC_INFORMATION_REPLAY">Public information replay</option>
          <option value="NEXORA_OBSERVED_REPLAY">Nexora observed replay</option>
        </select></label>
        <p className="data-footnote">Source reconstruction uses only the explicit source_available_at column; it is not proof Nexora observed that feed at that historical moment. Observed replay uses the server-recorded observed_at, so files imported today are not available to earlier simulated dates.</p>
        <button className="primary" onClick={() => void runReplay()} disabled={busy}>Run historical replay</button>
      </div>
    </div>
    {lastResult && <div className="nx-panel">
      <div className="panel-head"><div><div className="eyebrow">LATEST REPLAY RESULT</div><h3>{lastResult.status} · {lastResult.steps} steps</h3></div><b>{lastResult.no_trade_steps} no-trade decisions</b></div>
      <p className="data-footnote">Session {lastResult.session_id} · {lastResult.availability_policy} · Decision replay only. No fills or orders were simulated.</p>
      <div className="table-wrap"><table><thead><tr><th>Simulated UTC</th><th>Decision</th><th>Pair</th><th>Eligible</th><th>Rejected</th><th>Facts</th><th>Bars</th></tr></thead><tbody>
        {(lastResult.decisions ?? []).slice(0, 30).map((item: any) => <tr key={item.snapshot_id}><td>{item.simulated_at}</td><td>{item.action}</td><td>{item.symbol ?? '—'}</td><td>{item.eligible_candidates}</td><td>{item.rejected_candidates}</td><td>{item.fact_count}</td><td>{item.bar_count}</td></tr>)}
      </tbody></table></div>
    </div>}
    <div className="nx-panel">
      <div className="panel-head"><div><div className="eyebrow">REPLAY AUDIT</div><h3>Saved sessions</h3></div></div>
      {sessions.length ? sessions.map(item => <div className="nx-run-row" key={item.session_id}><div><b>{item.symbols.join(', ')} · {item.timeframe}</b><small>{item.availability_policy} · {item.result?.steps ?? 0} steps · {item.session_id}</small></div><strong>{item.status}</strong><span>{new Date(item.created_at).toLocaleString()}</span></div>) : <div className="empty"><b>No temporal replay sessions</b><span>Import timestamped bars and start a replay.</span></div>}
    </div>
  </section>
}

export default PointInTimeReplayPanel
