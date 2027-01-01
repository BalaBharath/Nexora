import { useEffect, useState } from 'react'
import TickResearchPanel from './TickResearchPanel'
import PointInTimeReplayPanel from './PointInTimeReplayPanel'
import NewsMacroPanel from './NewsMacroPanel'
import LiveMarketPanel from './LiveMarketPanel'
import LiveRecorderPanel from './LiveRecorderPanel'
import LivePaperPanel from './LivePaperPanel'
import LiveIntelligencePanel from './LiveIntelligencePanel'
import DataOperationsPanel from './DataOperationsPanel'
import ResearchValidationPanel from './ResearchValidationPanel'
import PortfolioRiskPanel from './PortfolioRiskPanel'
import PaperProtectionPanel from './PaperProtectionPanel'
import PaperCircuitBreakerPanel from './PaperCircuitBreakerPanel'
import PaperCurrencyExposurePanel from './PaperCurrencyExposurePanel'
import PaperProtectionMonitorPanel from './PaperProtectionMonitorPanel'
import PaperQuoteReliabilityPanel from './PaperQuoteReliabilityPanel'
import ContractMarginPanel from './ContractMarginPanel'
import { api } from './api'
import './data-hub.css'

type CatalogueItem = {
  symbol: string
  timeframe: string
  instrument_name: string
  asset_class: string
  bar_count: number
  first_timestamp: string
  last_timestamp: string
  source_count: number
  import_count: number
  latest_import_at: string | null
}

type ImportItem = {
  import_id: string
  uploaded_at: string
  symbol: string
  timeframe: string
  source: string
  rows_received: number
  rows_inserted: number
  first_timestamp: string
  last_timestamp: string
  validation_state: string
}

type TickCoverageItem = {
  symbol: string
  days_with_ticks: number
  no_data_days: number
  no_ticks_days: number
  failed_days: number
  tick_count: number
  valid_tick_count: number
  invalid_tick_count: number
  first_date: string | null
  last_date: string | null
}

type TickProviderStatus = {
  provider_id: string
  enabled: boolean
  data_terms_acknowledged: boolean
  connected: boolean
  note: string
}

type TickCoverage = {
  provider_id: string
  items: TickCoverageItem[]
  summary: {
    symbols_with_ticks: number
    days_with_ticks: number
    tick_count: number
    valid_tick_count: number
    invalid_tick_count: number
    no_data_days: number
    failed_days: number
  }
}

const RESAMPLE_TARGETS: Record<string, string[]> = {
  '1m': ['5m', '15m', '1h', '4h'],
  '5m': ['15m', '1h', '4h'],
  '15m': ['1h', '4h'],
  '1h': ['4h'],
}

type QualityReport = {
  symbol: string
  timeframe: string
  quality_status: string
  bar_count: number
  first_timestamp: string | null
  last_timestamp: string | null
  missing_interval_count: number
  gap_segment_count: number
  gaps: { from: string; to: string; missing_intervals: number }[]
  off_grid_transition_count: number
  invalid_ohlc_count: number
  estimated_completeness_pct: number
  calendar_assumption: string
}

function DataHub() {
  const [catalogue, setCatalogue] = useState<{ items: CatalogueItem[]; summary: any } | null>(null)
  const [imports, setImports] = useState<ImportItem[]>([])
  const [tickCoverage, setTickCoverage] = useState<TickCoverage | null>(null)
  const [tickProviderStatus, setTickProviderStatus] = useState<TickProviderStatus | null>(null)
  const [quality, setQuality] = useState<QualityReport | null>(null)
  const [symbol, setSymbol] = useState('EURUSD')
  const [timeframe, setTimeframe] = useState('1h')
  const [sourceTimeframe, setSourceTimeframe] = useState('1h')
  const [targetTimeframe, setTargetTimeframe] = useState('4h')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const targetOptions = RESAMPLE_TARGETS[sourceTimeframe] ?? []

  const loadData = async () => {
    setBusy(true)
    setError('')
    try {
      const [catalogueResult, importResult, tickResult, providerResult] = await Promise.all([
        api('/data/catalog'),
        api('/data/imports?limit=30'),
        api<TickCoverage>('/ticks/coverage'),
        api<TickProviderStatus>('/ticks/provider-status'),
      ])
      setCatalogue(catalogueResult)
      setImports(importResult.items ?? [])
      setTickCoverage(tickResult)
      setTickProviderStatus(providerResult)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const inspectQuality = async (selectedSymbol = symbol, selectedTimeframe = timeframe) => {
    setBusy(true)
    setError('')
    try {
      const result = await api<QualityReport>(
        `/data/quality?symbol=${encodeURIComponent(selectedSymbol)}&timeframe=${encodeURIComponent(selectedTimeframe)}`,
      )
      setQuality(result)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const resample = async () => {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const result = await api(
        `/data/resample?symbol=${encodeURIComponent(symbol)}&source_timeframe=${encodeURIComponent(sourceTimeframe)}&target_timeframe=${encodeURIComponent(targetTimeframe)}`,
        { method: 'POST' },
      )
      setMessage(`${result.target_bars_created} derived ${targetTimeframe} bars created. ${result.incomplete_buckets_skipped} incomplete buckets skipped.`)
      await loadData()
      await inspectQuality(symbol, targetTimeframe)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    void loadData()
    void inspectQuality('EURUSD', '1h')
  }, [])

  const tickSummary = tickCoverage?.summary

  return (
    <div className="data-hub">
      <div className="page-heading">
        <div className="eyebrow">FOREX DATA INTELLIGENCE / BUILD 3.4.0</div>
        <h1>Data hub</h1>
        <p>Inspect OHLC and historical tick archives, review source provenance, identify potential gaps and audit data quality.</p>
      </div>

      {error && <div className="data-message data-error">{error}</div>}
      {message && <div className="data-message data-success">{message}</div>}

      <div className="data-kpis">
        <div className="data-kpi"><span>Available datasets</span><b>{catalogue?.summary?.available_datasets ?? 0}</b><small>Symbol / timeframe combinations</small></div>
        <div className="data-kpi"><span>Symbols with data</span><b>{catalogue?.summary?.symbols_with_data ?? 0}</b><small>Across the research universe</small></div>
        <div className="data-kpi"><span>Archived bars</span><b>{Number(catalogue?.summary?.total_bars ?? 0).toLocaleString()}</b><small>Imported plus derived OHLC bars</small></div>
        <div className="data-kpi"><span>Import batches</span><b>{catalogue?.summary?.import_batches ?? 0}</b><small>Immutable upload records</small></div>
      </div>

      <TickResearchPanel />
      <DataOperationsPanel />
      <ResearchValidationPanel />
      <PortfolioRiskPanel />
      <PaperProtectionPanel />
      <PaperCircuitBreakerPanel />
      <PaperCurrencyExposurePanel />
      <PaperProtectionMonitorPanel />
      <PaperQuoteReliabilityPanel />
      <ContractMarginPanel />
      <PointInTimeReplayPanel />
      <NewsMacroPanel />
      <LiveMarketPanel />
      <LiveRecorderPanel />
      <LivePaperPanel />
      <LiveIntelligencePanel />
      <section className="panel">
        <div className="panel-head">
          <div><div className="eyebrow">HISTORICAL QUOTE ARCHIVE</div><h2>Tick coverage</h2><small className="data-footnote">Provider: {tickProviderStatus?.provider_id ?? 'dukascopy_s3'} · Adapter {tickProviderStatus?.enabled ? 'enabled' : 'disabled by default'} · {tickProviderStatus?.connected ? 'connected' : 'not connected'}</small></div>
          <button className="secondary" onClick={() => void loadData()} disabled={busy}>Refresh tick coverage</button>
        </div>
        <div className="data-kpis data-kpis-compact">
          <div className="data-kpi"><span>Pairs with ticks</span><b>{tickSummary?.symbols_with_ticks ?? 0} / 7</b></div>
          <div className="data-kpi"><span>Archived tick events</span><b>{Number(tickSummary?.tick_count ?? 0).toLocaleString()}</b></div>
          <div className="data-kpi"><span>Valid quote records</span><b>{Number(tickSummary?.valid_tick_count ?? 0).toLocaleString()}</b></div>
          <div className="data-kpi"><span>Flagged records</span><b>{Number(tickSummary?.invalid_tick_count ?? 0).toLocaleString()}</b></div>
        </div>
        <div className="table-wrap">
          <table><thead><tr><th>Pair</th><th>Days with ticks</th><th>Tick records</th><th>Valid</th><th>Flagged</th><th>First date</th><th>Last date</th><th>No object</th><th>Empty files</th><th>Failed days</th></tr></thead>
            <tbody>{(tickCoverage?.items ?? []).map(item => <tr key={item.symbol}>
              <td><b>{item.symbol}</b></td><td>{item.days_with_ticks.toLocaleString()}</td><td>{item.tick_count.toLocaleString()}</td>
              <td>{item.valid_tick_count.toLocaleString()}</td><td>{item.invalid_tick_count.toLocaleString()}</td>
              <td>{item.first_date ?? '—'}</td><td>{item.last_date ?? '—'}</td><td>{item.no_data_days}</td><td>{item.no_ticks_days}</td><td>{item.failed_days}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <p className="data-footnote">Historical Dukascopy S3 adapter is disabled by default. Downloading is a separate, explicitly acknowledged CLI task. Quote-volume fields are not market-book depth; the existing backtester still uses OHLC bars.</p>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div><div className="eyebrow">LOCAL ARCHIVE</div><h2>Dataset catalogue</h2></div>
          <button className="secondary" onClick={() => void loadData()} disabled={busy}>Refresh catalogue</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Instrument</th><th>Timeframe</th><th>Bars</th><th>First bar</th><th>Last bar</th><th>Sources</th><th>Imports</th><th>Inspect</th></tr></thead>
            <tbody>
              {(catalogue?.items ?? []).map(item => (
                <tr key={`${item.symbol}-${item.timeframe}`}>
                  <td><b>{item.symbol}</b><small>{item.instrument_name} · {item.asset_class}</small></td>
                  <td>{item.timeframe}</td>
                  <td>{item.bar_count.toLocaleString()}</td>
                  <td>{new Date(item.first_timestamp).toLocaleString()}</td>
                  <td>{new Date(item.last_timestamp).toLocaleString()}</td>
                  <td>{item.source_count}</td>
                  <td>{item.import_count}</td>
                  <td><button className="small-button" onClick={() => { setSymbol(item.symbol); setTimeframe(item.timeframe); void inspectQuality(item.symbol, item.timeframe) }}>Quality</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!catalogue?.items?.length && <div className="empty"><b>No archived datasets yet</b><span>Import a CSV or load the synthetic demo dataset first.</span></div>}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head"><div><div className="eyebrow">INTEGRITY CHECK</div><h2>Dataset quality report</h2></div></div>
        <div className="data-controls">
          <label>Instrument<select value={symbol} onChange={event => setSymbol(event.target.value)}>{['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD'].map(item => <option key={item}>{item}</option>)}</select></label>
          <label>Timeframe<select value={timeframe} onChange={event => setTimeframe(event.target.value)}>{['1m','5m','15m','1h','4h','1d'].map(item => <option key={item}>{item}</option>)}</select></label>
          <button className="primary" onClick={() => void inspectQuality()} disabled={busy}>Run quality check</button>
        </div>
        {quality && (
          <>
            <div className="quality-banner">
              <div><span>Quality state</span><b className={`quality-state ${quality.quality_status.toLowerCase()}`}>{quality.quality_status.replaceAll('_', ' ')}</b></div>
              <div><span>Estimated completeness</span><b>{quality.estimated_completeness_pct.toFixed(2)}%</b></div>
              <div><span>Bars inspected</span><b>{quality.bar_count.toLocaleString()}</b></div>
            </div>
            <div className="data-kpis data-kpis-compact">
              <div className="data-kpi"><span>Potential missing intervals</span><b>{quality.missing_interval_count.toLocaleString()}</b></div>
              <div className="data-kpi"><span>Gap segments</span><b>{quality.gap_segment_count}</b></div>
              <div className="data-kpi"><span>Invalid OHLC rows</span><b>{quality.invalid_ohlc_count}</b></div>
              <div className="data-kpi"><span>Off-grid transitions</span><b>{quality.off_grid_transition_count}</b></div>
            </div>
            {quality.gaps.length > 0 && <div className="table-wrap"><table><thead><tr><th>Previous timestamp</th><th>Next timestamp</th><th>Potential missing bars</th></tr></thead><tbody>{quality.gaps.map((gap, index) => <tr key={`${gap.from}-${index}`}><td>{new Date(gap.from).toLocaleString()}</td><td>{new Date(gap.to).toLocaleString()}</td><td>{gap.missing_intervals}</td></tr>)}</tbody></table></div>}
            <p className="data-footnote">{quality.calendar_assumption}</p>
          </>
        )}
      </section>

      <section className="panel">
        <div className="panel-head"><div><div className="eyebrow">TIMEFRAME ENGINE</div><h2>Build a derived timeframe</h2></div><span className="pill research-only">RESEARCH DATA ONLY</span></div>
        <div className="data-controls">
          <label>Instrument<select value={symbol} onChange={event => setSymbol(event.target.value)}>{['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD'].map(item => <option key={item}>{item}</option>)}</select></label>
          <label>Source timeframe<select value={sourceTimeframe} onChange={event => { const next = event.target.value; const options = RESAMPLE_TARGETS[next] ?? []; setSourceTimeframe(next); if (!options.includes(targetTimeframe)) setTargetTimeframe(options[0] ?? '') }}>{['1m','5m','15m','1h'].map(item => <option key={item}>{item}</option>)}</select></label>
          <label>Target timeframe<select value={targetTimeframe} onChange={event => setTargetTimeframe(event.target.value)}>{targetOptions.map(item => <option key={item}>{item}</option>)}</select></label>
          <button className="secondary" onClick={() => void resample()} disabled={busy || !targetTimeframe}>Create derived bars</button>
        </div>
        <p className="data-footnote">Only complete, UTC-aligned intraday buckets are stored. Existing target datasets are never overwritten or mixed. Daily resampling is disabled until a provider-specific session calendar is configured. Derived bars are labelled DERIVED and retain their source timeframe.</p>
      </section>

      <section className="panel">
        <div className="panel-head"><div><div className="eyebrow">PROVENANCE</div><h2>Recent import history</h2></div><span className="muted">Latest {imports.length} batches</span></div>
        <div className="table-wrap">
          <table><thead><tr><th>Imported at</th><th>Instrument</th><th>Timeframe</th><th>Source</th><th>Rows received</th><th>Rows inserted</th><th>Validation</th></tr></thead>
            <tbody>{imports.map(item => <tr key={item.import_id}><td>{new Date(item.uploaded_at).toLocaleString()}</td><td><b>{item.symbol}</b></td><td>{item.timeframe}</td><td>{item.source}</td><td>{item.rows_received.toLocaleString()}</td><td>{item.rows_inserted.toLocaleString()}</td><td><span className="pill implemented">{item.validation_state}</span></td></tr>)}</tbody>
          </table>
          {!imports.length && <div className="empty"><b>No import batches recorded</b><span>Import a CSV to see its validation and provenance record here.</span></div>}
        </div>
      </section>
    </div>
  )
}

export default DataHub
