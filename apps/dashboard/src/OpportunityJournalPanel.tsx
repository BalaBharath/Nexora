import { useCallback, useEffect, useState } from 'react'
import { api, post } from './api'
import './opportunity-journal.css'

type Mode = 'LIVE_REAL' | 'LIVE_PAPER' | 'HISTORICAL_PAPER'
type JournalEvent = {
  event_id: string
  event_time: string
  event_type: string
  symbol: string
  timeframe: string
  strategy_id?: string | null
  direction?: string | null
  signal_strength?: number | null
  rank?: number | null
  data_state?: string | null
  regime?: string | null
  reason?: string | null
  bar_close_time?: string | null
  broker_label?: string
}
type CaptureResult = {
  recorded: boolean
  captured_at: string
  candidates_seen?: number
  events_written?: number
  candidates_no_longer_qualified?: number
  active_adapter_connected?: boolean
  reason?: string | null
}

const displayTime = (value?: string | null) => {
  if (!value) return '—'
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString()
}
const strength = (value?: number | null) => value == null ? '—' : `${(value * 100).toFixed(1)} rule points`
const label = (value: string) => value.replaceAll('_', ' ').toLowerCase()

export default function OpportunityJournalPanel({ mode }: { mode: Mode }) {
  const [monitoring, setMonitoring] = useState(false)
  const [events, setEvents] = useState<JournalEvent[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [lastCapture, setLastCapture] = useState<CaptureResult | null>(null)

  const refresh = useCallback(async () => {
    try {
      const result = await api<{ items: JournalEvent[]; total_count: number }>(
        '/live-market/opportunity-journal/events?limit=40',
      )
      setEvents(result.items || [])
      setTotal(result.total_count || 0)
    } catch (reason) {
      setError((reason as Error).message || 'Unable to load opportunity history')
    }
  }, [])

  const capture = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await post('/live-market/opportunity-journal/capture', {}) as CaptureResult
      setLastCapture(result)
      if (result.reason) setError(result.reason)
      await refresh()
    } catch (reason) {
      setError((reason as Error).message || 'Opportunity capture failed')
    } finally {
      setLoading(false)
    }
  }, [refresh])

  useEffect(() => { void refresh() }, [refresh])
  useEffect(() => {
    if (mode !== 'LIVE_PAPER') setMonitoring(false)
  }, [mode])
  useEffect(() => {
    if (!monitoring || mode !== 'LIVE_PAPER') return
    void capture()
    const timer = window.setInterval(() => { void capture() }, 15000)
    return () => window.clearInterval(timer)
  }, [monitoring, mode, capture])

  return <section className="oj-panel">
    <div className="oj-heading">
      <div>
        <span className="oj-eyebrow">BUILD 3.7.0 · APPEND-ONLY RESEARCH HISTORY</span>
        <h2>Opportunity & data-state journal</h2>
        <p>Preserves newly detected candidates, candidates that stop qualifying, and pair data-state transitions.</p>
      </div>
      <div className="oj-controls">
        <span className={`oj-state ${monitoring ? 'active' : ''}`}>{monitoring ? 'CAPTURING · 15s' : 'CAPTURE PAUSED'}</span>
        {mode === 'LIVE_PAPER' && <button className={monitoring ? 'oj-stop' : 'oj-start'} onClick={() => setMonitoring(value => !value)}>
          {monitoring ? 'Pause journal' : 'Start journal'}
        </button>}
        <button className="oj-refresh" onClick={() => void refresh()} disabled={loading}>Refresh history</button>
      </div>
    </div>

    {error && <div className="oj-message error">{error}</div>}
    {mode !== 'LIVE_PAPER' && <div className="oj-message">Journal history is viewable in this mode, but live capture is available only in Live-Paper.</div>}
    {lastCapture && <div className="oj-capture-note">
      Last capture: {displayTime(lastCapture.captured_at)} · {lastCapture.recorded
        ? `${lastCapture.candidates_seen || 0} current candidates · ${lastCapture.events_written || 0} new events`
        : 'not recorded'}
    </div>}

    <div className="oj-summary">
      <div><span>Stored events</span><b>{total.toLocaleString()}</b></div>
      <div><span>Visible events</span><b>{events.length}</b></div>
      <div><span>Capture cadence</span><b>15 seconds</b></div>
      <div><span>Order routing</span><b>Disabled</b></div>
    </div>

    <div className="oj-event-list">
      {events.map(event => <article className="oj-event" key={event.event_id}>
        <div className="oj-event-top">
          <span className={`oj-event-type ${event.event_type.toLowerCase().replaceAll('_', '-')}`}>{label(event.event_type)}</span>
          <time>{displayTime(event.event_time)}</time>
        </div>
        <div className="oj-event-main">
          <strong>{event.symbol}</strong>
          {event.direction && <span>{event.direction}</span>}
          {event.strategy_id && <span>{label(event.strategy_id)}</span>}
          {event.signal_strength != null && <span>{strength(event.signal_strength)}</span>}
          {event.rank != null && event.rank > 0 && <span>Rank #{event.rank}</span>}
          {event.data_state && <span>Data: {label(event.data_state)}</span>}
        </div>
        <p>{event.reason || 'No additional reason recorded.'}</p>
        <small>{event.regime ? `${label(event.regime)} · ` : ''}{event.broker_label || 'Source unavailable'} · {event.bar_close_time ? `bar ${displayTime(event.bar_close_time)}` : event.timeframe}</small>
      </article>)}
      {!events.length && <div className="oj-empty"><b>No opportunity events recorded yet</b><span>In Live-Paper, connect the intended MT5 broker and start the journal to capture research snapshots.</span></div>}
    </div>
    <div className="oj-footnote">Capture runs only while this cockpit is open and the journal is enabled. Closing the page or stopping the journal stops further captures. Events are append-only. This is an observation journal, not an autonomous trading agent or alert-delivery service.</div>
  </section>
}
