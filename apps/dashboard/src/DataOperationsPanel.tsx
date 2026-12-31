import { useEffect, useState } from 'react'
import { api } from './api'

type DataSummary = {
  storage: {
    total_bytes: number
    total_files: number
    free_bytes_on_data_volume: number | null
    categories: Record<string, { bytes: number; files: number }>
  }
  historical_ticks: {
    symbols_with_completed_days: number
    completed_days_across_pairs: number
    tick_count: number
    valid_tick_count: number
    invalid_tick_count: number
    daily_estimate_complete_for_all_seven_pairs: boolean
    sampled_pairs_raw_bytes_per_weekday: number
    sampled_pairs_parquet_bytes_per_weekday: number
    symbols: Array<{
      symbol: string
      complete_days: number
      sample_days_for_estimate: number
      tick_count: number
      raw_bytes: number
      normalized_parquet_bytes: number
      missing_archive_file_days: number
      average_raw_bytes_per_complete_day: number | null
      average_parquet_bytes_per_complete_day: number | null
      first_date: string | null
      last_date: string | null
    }>
  }
  point_in_time: { facts: number; bars: number; gdelt_gkg_facts: number; gdelt_doc_facts: number }
  network_requests_made: number
  notes: string[]
}

type Plan = {
  symbols: string[]
  calendar_days: number
  weekday_count_estimate: number
  maximum_daily_objects_if_every_calendar_day_exists: number
  weekday_object_estimate: number
  estimated_raw_plus_parquet_bytes: number | null
  estimated_size_is_complete_for_all_selected_pairs: boolean
  estimates_by_symbol: Array<{ symbol: string; sample_complete_days: number; estimated_combined_bytes: number | null }>
  network_requests_made: number
  download_started: boolean
  requester_pays_warning: string
  next_step: string
}

const fmtBytes = (value: number | null | undefined) => {
  if (value == null) return 'Not enough local samples'
  if (value < 1024) return `${value} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let n = value / 1024
  let index = 0
  while (n >= 1024 && index < units.length - 1) { n /= 1024; index += 1 }
  return `${n.toFixed(2)} ${units[index]}`
}

function DataOperationsPanel() {
  const [summary, setSummary] = useState<DataSummary | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [symbols, setSymbols] = useState('EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,USDCHF,NZDUSD')
  const [startDate, setStartDate] = useState('2024-01-15')
  const [endDate, setEndDate] = useState('2024-01-17')
  const [timeframe, setTimeframe] = useState('5m')
  const [sourceDelay, setSourceDelay] = useState('1')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const refresh = async () => {
    setBusy(true); setError('')
    try { setSummary(await api<DataSummary>('/data-ops/summary')) }
    catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  useEffect(() => { void refresh() }, [])

  const makePlan = async () => {
    setBusy(true); setError(''); setMessage(''); setPlan(null)
    try {
      const query = new URLSearchParams({ start_date: startDate, end_date: endDate, symbols })
      setPlan(await api<Plan>(`/data-ops/plan?${query.toString()}`))
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const importPit = async () => {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await api<any>('/data-ops/import-pit-bars', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbols: symbols.split(',').map(value => value.trim()).filter(Boolean),
          timeframe, start_date: startDate, end_date: endDate,
          provider_id: 'dukascopy_s3', source_delay_seconds: Number(sourceDelay),
        }),
      })
      const failed = (result.results ?? []).filter((item: any) => item.status === 'FAILED').length
      setMessage(`PIT import finished: ${result.rows_inserted} bars inserted, ${result.duplicates_ignored} duplicates, ${failed} pair failures. No network download was made.`)
      await refresh()
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const categoryLabels: Record<string, string> = {
    raw_tick_archive: 'Raw BI5 tick files',
    normalized_tick_archive: 'Normalized tick Parquet',
    derived_tick_bars: 'Derived quote bars',
    raw_news_archives: 'Raw GDELT news archives',
    sqlite_database_and_sidecars: 'SQLite database and WAL',
    other_data: 'Other local data',
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div><div className="eyebrow">BUILDS 1.9.0–2.0.0 / ARCHIVE OPERATIONS</div><h2>Historical data operations</h2><small className="data-footnote">Local coverage and disk inspection · no provider requests</small></div>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>{busy ? 'Working…' : 'Refresh storage'}</button>
      </div>
      {error && <div className="data-message data-error">{error}</div>}
      {message && <div className="data-message data-success">{message}</div>}
      <div className="data-kpis data-kpis-compact">
        <div className="data-kpi"><span>DATA directory</span><b>{fmtBytes(summary?.storage.total_bytes)}</b><small>{summary?.storage.total_files.toLocaleString() ?? '—'} files</small></div>
        <div className="data-kpi"><span>Free on data volume</span><b>{fmtBytes(summary?.storage.free_bytes_on_data_volume)}</b><small>Volume containing DATA_DIR</small></div>
        <div className="data-kpi"><span>Completed tick days</span><b>{summary?.historical_ticks.completed_days_across_pairs.toLocaleString() ?? 0}</b><small>{summary?.historical_ticks.symbols_with_completed_days ?? 0} / 7 pairs</small></div>
        <div className="data-kpi"><span>PIT facts / bars</span><b>{summary ? `${summary.point_in_time.facts.toLocaleString()} / ${summary.point_in_time.bars.toLocaleString()}` : '—'}</b><small>News, macro and temporal bars</small></div>
      </div>
      {summary && <>
        <h3>Local storage by category</h3>
        <div className="table-wrap"><table><thead><tr><th>Archive</th><th>Size</th><th>Files</th></tr></thead><tbody>
          {Object.entries(summary.storage.categories).map(([key, item]) => <tr key={key}><td>{categoryLabels[key] ?? key}</td><td>{fmtBytes(item.bytes)}</td><td>{item.files.toLocaleString()}</td></tr>)}
        </tbody></table></div>
        <div className="nx-panel">
          <div className="eyebrow">TICK HISTORY / SOURCE MEASUREMENTS</div>
          <div className="data-kpis data-kpis-compact">
            <div className="data-kpi"><span>All archived ticks</span><b>{summary.historical_ticks.tick_count.toLocaleString()}</b></div>
            <div className="data-kpi"><span>Valid quotes</span><b>{summary.historical_ticks.valid_tick_count.toLocaleString()}</b></div>
            <div className="data-kpi"><span>Flagged records</span><b>{summary.historical_ticks.invalid_tick_count.toLocaleString()}</b></div>
            <div className="data-kpi"><span>Measured raw + Parquet / weekday</span><b>{fmtBytes((summary.historical_ticks.sampled_pairs_raw_bytes_per_weekday + summary.historical_ticks.sampled_pairs_parquet_bytes_per_weekday) || null)}</b><small>{summary.historical_ticks.daily_estimate_complete_for_all_seven_pairs ? 'All seven pairs sampled' : 'Sampled pairs only; some rates unavailable'}</small></div>
          </div>
          <div className="table-wrap"><table><thead><tr><th>Pair</th><th>Complete days</th><th>Size samples</th><th>Missing files</th><th>Ticks</th><th>Raw BI5</th><th>Parquet</th><th>Coverage</th></tr></thead><tbody>
            {summary.historical_ticks.symbols.map(item => <tr key={item.symbol}><td><b>{item.symbol}</b></td><td>{item.complete_days}</td><td>{item.sample_days_for_estimate}</td><td>{item.missing_archive_file_days}</td><td>{item.tick_count.toLocaleString()}</td><td>{fmtBytes(item.raw_bytes)}</td><td>{fmtBytes(item.normalized_parquet_bytes)}</td><td>{item.first_date ?? '—'} – {item.last_date ?? '—'}</td></tr>)}
          </tbody></table></div>
          <p className="data-footnote">A size sample requires both the raw BI5 file and normalized Parquet file to exist locally. Missing files are counted separately and never treated as zero-byte samples or extrapolated to pairs without evidence.</p>
        </div>
      </>}
      <div className="nx-panel">
        <div className="eyebrow">1 / DRY-RUN ACQUISITION PLAN</div><h3>Estimate a historical tick download</h3>
        <div className="nx-toolbar">
          <label>Pairs (comma-separated)<input value={symbols} onChange={event => setSymbols(event.target.value)} /></label>
          <label>Start date<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)} /></label>
          <label>End date<input type="date" value={endDate} onChange={event => setEndDate(event.target.value)} /></label>
          <button className="secondary" onClick={() => void makePlan()} disabled={busy}>Build dry-run plan</button>
        </div>
        {plan && <>
          <div className="data-kpis data-kpis-compact">
            <div className="data-kpi"><span>Estimated raw + Parquet</span><b>{fmtBytes(plan.estimated_raw_plus_parquet_bytes)}</b></div>
            <div className="data-kpi"><span>Weekdays in range</span><b>{plan.weekday_count_estimate}</b></div>
            <div className="data-kpi"><span>Weekday object estimate</span><b>{plan.weekday_object_estimate.toLocaleString()}</b></div>
            <div className="data-kpi"><span>Network requests made</span><b>{plan.network_requests_made}</b></div>
          </div>
          <div className="table-wrap"><table><thead><tr><th>Pair</th><th>Sample days</th><th>Estimated combined archive</th></tr></thead><tbody>
            {plan.estimates_by_symbol.map(item => <tr key={item.symbol}><td>{item.symbol}</td><td>{item.sample_complete_days}</td><td>{fmtBytes(item.estimated_combined_bytes)}</td></tr>)}
          </tbody></table></div>
          <p className="data-footnote">{plan.requester_pays_warning} {plan.next_step}</p>
          <p className="data-footnote">This is a dry-run only. It does not download BI5 files, contact S3, acknowledge data rights or estimate the AWS bill.</p>
        </>}
      </div>
      <div className="nx-panel">
        <div className="eyebrow">2 / LOCAL TICK-BAR TO PIT IMPORT</div><h3>Prepare timestamped history for replay</h3>
        <div className="nx-toolbar">
          <label>Bar timeframe<select value={timeframe} onChange={event => setTimeframe(event.target.value)}>{['1m','5m','15m','1h','4h','1d'].map(value => <option key={value}>{value}</option>)}</select></label>
          <label>Source availability delay (seconds)<input type="number" min="0" max="3600" step="0.1" value={sourceDelay} onChange={event => setSourceDelay(event.target.value)} /></label>
          <button className="secondary" onClick={() => void importPit()} disabled={busy}>Import existing local bars</button>
        </div>
        <p className="data-footnote">Reads already-built, complete Dukascopy tick-derived bars from local .data and adds mid-price bars to the immutable point-in-time archive. The selected range is capped at 31 days and 10,000 possible bars per pair. No S3 request is made.</p>
      </div>
      <p className="data-footnote">News coverage: {summary?.point_in_time.gdelt_gkg_facts.toLocaleString() ?? 0} GDELT GKG facts and {summary?.point_in_time.gdelt_doc_facts.toLocaleString() ?? 0} GDELT DOC facts are stored as point-in-time facts. Full article text is not downloaded by this panel.</p>
    </section>
  )
}

export default DataOperationsPanel
