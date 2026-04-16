import { useState, useEffect, useRef } from 'react'
import { useParams, Link } from 'react-router-dom'
import { startTranslation, liveStream, approveSegment, exportTranslated, fetchSettings } from '../api'

export default function LiveTranslation() {
  const { filename } = useParams()
  const name = decodeURIComponent(filename)
  const [session, setSession] = useState(null)
  const [activeIdx, setActiveIdx] = useState(0)
  const [draft, setDraft] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [sourceLang, setSourceLang] = useState('en')
  const [targetLang, setTargetLang] = useState('id')
  const abortRef = useRef(null)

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
      const firstPending = ses.segments.findIndex((x) => !x.approved)
      if (firstPending >= 0) setActiveIdx(firstPending)
    })()
  }, [name])

  if (!session) return <div style={{ padding: '2rem' }}>Loading...</div>

  const segments = session.segments
  const active = segments[activeIdx]
  const approvedCount = segments.filter((s) => s.approved).length

  async function requestTranslation() {
    if (!active) return
    setStreaming(true)
    setDraft('')
    const ctrl = new AbortController()
    abortRef.current = ctrl
    const resp = await liveStream(name, active.id, active.source, '', { source_lang: sourceLang, target_lang: targetLang })
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    let acc = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const parts = buf.split('\n\n')
      buf = parts.pop()
      for (const p of parts) {
        if (!p.startsWith('data:')) continue
        const payload = JSON.parse(p.slice(5).trim())
        if (payload.token) {
          acc += payload.token
          setDraft((d) => d + payload.token)
        }
        if (payload.done) { setStreaming(false); return acc }
        if (payload.error) { setStreaming(false); alert(payload.error); return acc }
      }
    }
    setStreaming(false)
    return acc
  }

  async function handleApprove() {
    if (!draft.trim()) return
    await approveSegment(name, active.id, draft)
    const updated = { ...session, segments: segments.map((s, i) => i === activeIdx ? { ...s, translation: draft, approved: true } : s) }
    setSession(updated)
    setDraft('')
    const nextIdx = segments.findIndex((x, i) => i > activeIdx && !x.approved)
    if (nextIdx >= 0) setActiveIdx(nextIdx)
  }

  function handleSkip() {
    const nextIdx = segments.findIndex((x, i) => i > activeIdx && !x.approved)
    if (nextIdx >= 0) setActiveIdx(nextIdx)
  }

  async function handleExport() {
    const r = await exportTranslated(name)
    alert(`Exported: ${r.filename}`)
  }

  return (
    <div style={{ padding: '1rem', maxWidth: 1100, margin: '0 auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1>Live Translation — {name}</h1>
        <Link to="/">← Back</Link>
      </div>

      <div style={{ display: 'flex', gap: '1rem', margin: '1rem 0', alignItems: 'center' }}>
        <label>From: <input value={sourceLang} onChange={(e) => setSourceLang(e.target.value)} style={{ width: 60 }} /></label>
        <label>To: <input value={targetLang} onChange={(e) => setTargetLang(e.target.value)} style={{ width: 60 }} /></label>
        <div style={{ flex: 1 }}>
          <progress value={approvedCount} max={segments.length} style={{ width: '100%' }} />
          <span style={{ fontSize: 12, color: '#666' }}>{approvedCount} / {segments.length} approved</span>
        </div>
        <button onClick={handleExport} style={{ background: '#ff9800', color: 'white', border: 'none', padding: '0.5rem 1rem', borderRadius: 4, cursor: 'pointer' }}>Export ODT</button>
      </div>

      {!active ? (
        <p>All segments approved. You can export now.</p>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
          <div>
            <h3>Source ({active.type})</h3>
            <div style={{ padding: '1rem', border: '1px solid #ddd', borderRadius: 4, background: '#fafafa', minHeight: 160 }}>
              {active.source}
            </div>
          </div>
          <div>
            <h3>Translation</h3>
            <textarea value={draft} onChange={(e) => setDraft(e.target.value)} style={{ width: '100%', minHeight: 160, padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd' }} />
            <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem' }}>
              <button onClick={requestTranslation} disabled={streaming} style={{ background: '#2196f3', color: 'white', border: 'none', padding: '0.5rem 1rem', borderRadius: 4, cursor: 'pointer' }}>
                {streaming ? 'Translating...' : 'Translate'}
              </button>
              <button onClick={handleApprove} disabled={!draft.trim()} style={{ background: '#4caf50', color: 'white', border: 'none', padding: '0.5rem 1rem', borderRadius: 4, cursor: 'pointer' }}>Approve</button>
              <button onClick={handleSkip} style={{ background: 'none', border: '1px solid #999', padding: '0.5rem 1rem', borderRadius: 4, cursor: 'pointer' }}>Skip</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
