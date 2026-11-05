import { useState, useEffect, useRef } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  startTranslation, resetSession, completeStart, completePause, completeResume,
  completeStop, approveSegment, exportTranslated, fetchSettings,
} from '../api'

export default function CompleteDocument() {
  const { filename } = useParams()
  const name = decodeURIComponent(filename)
  const [session, setSession] = useState(null)
  const [status, setStatus] = useState('idle') // idle | running | paused | done | stopped
  const [sourceLang, setSourceLang] = useState('en')
  const [targetLang, setTargetLang] = useState('id')
  const readerRef = useRef(null)

  async function loadSession() {
    const s = await fetchSettings()
    setSourceLang(s.source_lang || 'en')
    setTargetLang(s.target_lang || 'id')
    const ses = await startTranslation(name, {
      include_headers_footers: s.include_headers_footers,
      include_footnotes: s.include_footnotes,
      include_captions: s.include_captions,
      source_lang: s.source_lang,
      target_lang: s.target_lang,
    })
    setSession(ses)
    setStatus('idle')
  }

  useEffect(() => { loadSession() }, [name])

  async function handleReset() {
    if (!confirm('Reset session? Semua terjemahan yang belum di-export akan hilang.')) return
    await resetSession(name)
    await loadSession()
  }

  if (!session) return <div className="page"><p className="text-muted">Loading...</p></div>

  const segments = session.segments
  const approvedCount = segments.filter((s) => s.approved).length

  async function startRun() {
    setStatus('running')
    const resp = await completeStart(name, 5, '', { source_lang: sourceLang, target_lang: targetLang })
    const reader = resp.body.getReader()
    readerRef.current = reader
    const decoder = new TextDecoder()
    let buf = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const parts = buf.split('\n\n')
      buf = parts.pop()
      for (const p of parts) {
        if (!p.startsWith('data:')) continue
        const payload = JSON.parse(p.slice(5).trim())
        if (payload.segment != null && payload.index != null) {
          setSession((prev) => ({
            ...prev,
            segments: prev.segments.map((s, i) => i === payload.index ? payload.segment : s),
          }))
        }
        if (payload.done) {
          setStatus(payload.stopped ? 'stopped' : 'done')
          return
        }
      }
    }
    setStatus('done')
  }

  async function onPause() { await completePause(name); setStatus('paused') }
  async function onResume() { await completeResume(name); setStatus('running') }
  async function onStop() { await completeStop(name); setStatus('stopped') }

  function onEdit(idx, newText) {
    setSession((prev) => ({
      ...prev,
      segments: prev.segments.map((s, i) => i === idx ? { ...s, translation: newText, approved: true } : s),
    }))
    approveSegment(name, segments[idx].id, newText, !!segments[idx].fuzzy)
  }

  async function onExport() {
    const r = await exportTranslated(name)
    alert(`Exported: ${r.filename}`)
  }

  const statusBadge = {
    idle: <span className="badge badge-gray">idle</span>,
    running: <span className="badge badge-blue">running</span>,
    paused: <span className="badge badge-orange">paused</span>,
    done: <span className="badge badge-green">done</span>,
    stopped: <span className="badge badge-gray">stopped</span>,
  }[status]

  return (
    <div className="page-wide">
      <div className="row" style={{ justifyContent: 'space-between', marginBottom: '.75rem' }}>
        <h1 style={{ marginBottom: 0 }}>Complete Document</h1>
        <Link to="/" className="btn btn-ghost">← Back</Link>
      </div>
      <p className="text-muted" style={{ marginBottom: '1rem', fontSize: '.8rem', fontFamily: 'monospace' }}>{name}</p>

      <div className="toolbar">
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.4rem' }}>
          From <input value={sourceLang} onChange={(e) => setSourceLang(e.target.value)} className="lang-input" />
        </label>
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.4rem' }}>
          To <input value={targetLang} onChange={(e) => setTargetLang(e.target.value)} className="lang-input" />
        </label>

        {status === 'idle' && <button onClick={startRun} className="btn btn-primary">Start</button>}
        {status === 'running' && <button onClick={onPause} className="btn btn-warning">Pause</button>}
        {status === 'paused' && <button onClick={onResume} className="btn btn-primary">Resume</button>}
        {(status === 'running' || status === 'paused') && <button onClick={onStop} className="btn btn-danger">Stop</button>}
        <button onClick={onExport} className="btn btn-success">Export ODT</button>
        {(status === 'idle' || status === 'done' || status === 'stopped') && (
          <button onClick={handleReset} className="btn btn-ghost" title="Hapus session dan mulai dari awal">Reset</button>
        )}

        {statusBadge}

        <div style={{ flex: 1 }}>
          <div className="progress-wrap">
            <progress value={approvedCount} max={segments.length} />
            <span className="text-muted" style={{ fontSize: '.75rem' }}>{approvedCount} / {segments.length}</span>
          </div>
        </div>
      </div>

      <div className="segment-grid">
        <div className="segment-grid-header">Source</div>
        <div className="segment-grid-header">Translation</div>
        {segments.map((s, idx) => (
          <div key={s.id} style={{ display: 'contents' }}>
            <div className="segment-source">
              <div className="segment-source-type">{s.type}</div>
              <div>{s.source}</div>
            </div>
            <div className="segment-translation">
              <textarea
                value={s.translation || ''}
                onChange={(e) => onEdit(idx, e.target.value)}
                className={s.approved ? 'approved' : ''}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
