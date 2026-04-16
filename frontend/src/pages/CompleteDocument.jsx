import { useState, useEffect, useRef } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  startTranslation, completeStart, completePause, completeResume,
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

  useEffect(() => {
    (async () => {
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
    })()
  }, [name])

  if (!session) return <div style={{ padding: '2rem' }}>Loading...</div>

  const segments = session.segments
  const approvedCount = segments.filter((s) => s.approved).length

  async function startRun() {
    setStatus('running')
    const resp = await completeStart(name, 10, '', { source_lang: sourceLang, target_lang: targetLang })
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
    approveSegment(name, segments[idx].id, newText)
  }

  async function onExport() {
    const r = await exportTranslated(name)
    alert(`Exported: ${r.filename}`)
  }

  return (
    <div style={{ padding: '1rem', maxWidth: 1400, margin: '0 auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1>Complete Document — {name}</h1>
        <Link to="/">← Back</Link>
      </div>

      <div style={{ display: 'flex', gap: '0.5rem', margin: '1rem 0', alignItems: 'center' }}>
        <label>From: <input value={sourceLang} onChange={(e) => setSourceLang(e.target.value)} style={{ width: 60 }} /></label>
        <label>To: <input value={targetLang} onChange={(e) => setTargetLang(e.target.value)} style={{ width: 60 }} /></label>

        {status === 'idle' && <button onClick={startRun} style={btn('#2196f3')}>Start</button>}
        {status === 'running' && <button onClick={onPause} style={btn('#ff9800')}>Pause</button>}
        {status === 'paused' && <button onClick={onResume} style={btn('#2196f3')}>Resume</button>}
        {(status === 'running' || status === 'paused') && <button onClick={onStop} style={btn('#f44336')}>Stop</button>}
        <button onClick={onExport} style={btn('#4caf50')}>Export ODT</button>

        <div style={{ flex: 1 }}>
          <progress value={approvedCount} max={segments.length} style={{ width: '100%' }} />
          <span style={{ fontSize: 12, color: '#666' }}>{approvedCount} / {segments.length} — {status}</span>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem' }}>
        {segments.map((s, idx) => (
          <div key={s.id} style={{ display: 'contents' }}>
            <div style={{ padding: '0.75rem', border: '1px solid #eee', borderRadius: 4, background: '#fafafa' }}>
              <div style={{ fontSize: 11, color: '#999' }}>{s.type}</div>
              <div>{s.source}</div>
            </div>
            <textarea
              value={s.translation || ''}
              onChange={(e) => onEdit(idx, e.target.value)}
              style={{
                padding: '0.75rem',
                border: s.approved ? '1px solid #4caf50' : '1px solid #ddd',
                borderRadius: 4,
                resize: 'vertical',
                minHeight: 60,
                fontFamily: 'inherit',
              }}
            />
          </div>
        ))}
      </div>
    </div>
  )
}

function btn(bg) {
  return { background: bg, color: 'white', border: 'none', padding: '0.5rem 1rem', borderRadius: 4, cursor: 'pointer' }
}
