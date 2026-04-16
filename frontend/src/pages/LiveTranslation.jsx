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
  const [showDoc, setShowDoc] = useState(true)

  const segmentsRef = useRef([])
  const sourceLangRef = useRef('en')
  const targetLangRef = useRef('id')
  const nameRef = useRef(name)
  const activeRowRef = useRef(null)

  useEffect(() => {
    (async () => {
      const s = await fetchSettings()
      const sl = s.source_lang || 'en'
      const tl = s.target_lang || 'id'
      setSourceLang(sl); sourceLangRef.current = sl
      setTargetLang(tl); targetLangRef.current = tl
      const ses = await startTranslation(name, {
        include_headers_footers: s.include_headers_footers,
        include_footnotes: s.include_footnotes,
        include_captions: s.include_captions,
        source_lang: sl,
        target_lang: tl,
      })
      setSession(ses)
      segmentsRef.current = ses.segments
      const firstPending = ses.segments.findIndex((x) => !x.approved)
      if (firstPending >= 0) {
        setActiveIdx(firstPending)
        goToSegment(ses.segments, firstPending, sl, tl)
      }
    })()
  }, [name])

  // Scroll active row into view when activeIdx changes
  useEffect(() => {
    if (activeRowRef.current) {
      activeRowRef.current.scrollIntoView({ block: 'center', behavior: 'smooth' })
    }
  }, [activeIdx])

  function goToSegment(segs, idx, sl, tl) {
    const seg = segs[idx]
    if (!seg) return
    if (seg.approved) {
      setDraft(seg.translation || '')
    } else if (seg.translation) {
      setDraft(seg.translation)
    } else {
      streamSegment(segs, idx, sl ?? sourceLangRef.current, tl ?? targetLangRef.current)
    }
  }

  async function streamSegment(segs, idx, sl, tl) {
    const seg = segs[idx]
    if (!seg) return
    setStreaming(true)
    setDraft('')
    const resp = await liveStream(
      nameRef.current, seg.id, seg.source, '',
      { source_lang: sl ?? sourceLangRef.current, target_lang: tl ?? targetLangRef.current },
    )
    const reader = resp.body.getReader()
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
        if (payload.token) setDraft((d) => d + payload.token)
        if (payload.done) { setStreaming(false); return }
        if (payload.error) { setStreaming(false); alert(payload.error); return }
      }
    }
    setStreaming(false)
  }

  async function handleApprove() {
    if (!draft.trim()) return
    const segs = segmentsRef.current
    const seg = segs[activeIdx]
    await approveSegment(name, seg.id, draft)
    const updated = segs.map((s, i) =>
      i === activeIdx ? { ...s, translation: draft, approved: true } : s
    )
    segmentsRef.current = updated
    setSession((prev) => ({ ...prev, segments: updated }))
    setDraft('')
    const nextIdx = updated.findIndex((x, i) => i > activeIdx && !x.approved)
    if (nextIdx >= 0) {
      setActiveIdx(nextIdx)
      goToSegment(updated, nextIdx)
    }
  }

  function handleSkip() {
    const segs = segmentsRef.current
    const nextIdx = segs.findIndex((x, i) => i > activeIdx && !x.approved)
    if (nextIdx >= 0) {
      setActiveIdx(nextIdx)
      goToSegment(segs, nextIdx)
    }
  }

  function handleJumpTo(idx) {
    const segs = segmentsRef.current
    setActiveIdx(idx)
    setDraft(segs[idx]?.translation || '')
    // Don't auto-stream when user clicks; let them decide with Re-translate
    if (!segs[idx]?.approved && !segs[idx]?.translation) {
      streamSegment(segs, idx)
    }
  }

  function handleRetranslate() {
    streamSegment(segmentsRef.current, activeIdx)
  }

  async function handleExport() {
    const r = await exportTranslated(name)
    alert(`Exported: ${r.filename}`)
  }

  if (!session) return <div className="page"><p className="text-muted">Loading...</p></div>

  const segments = session.segments
  const active = segments[activeIdx]
  const approvedCount = segments.filter((s) => s.approved).length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 49px)' }}>

      {/* Top bar */}
      <div style={{ padding: '.6rem 1.25rem', borderBottom: '1px solid var(--border)', background: 'var(--surface)', display: 'flex', alignItems: 'center', gap: '.75rem', flexShrink: 0 }}>
        <Link to="/" className="btn btn-ghost" style={{ padding: '.3rem .7rem' }}>← Back</Link>
        <span style={{ fontWeight: 600, fontSize: '.9rem' }}>Live Translation</span>
        <span className="text-muted" style={{ fontSize: '.8rem', fontFamily: 'monospace' }}>{name}</span>
        <div style={{ flex: 1 }} />
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.35rem', fontSize: '.8rem' }}>
          From <input value={sourceLang} onChange={(e) => { setSourceLang(e.target.value); sourceLangRef.current = e.target.value }} className="lang-input" style={{ width: 48 }} />
        </label>
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.35rem', fontSize: '.8rem' }}>
          To <input value={targetLang} onChange={(e) => { setTargetLang(e.target.value); targetLangRef.current = e.target.value }} className="lang-input" style={{ width: 48 }} />
        </label>
        <div style={{ minWidth: 160 }}>
          <div className="progress-wrap">
            <progress value={approvedCount} max={segments.length} />
            <span className="text-muted" style={{ fontSize: '.72rem' }}>{approvedCount} / {segments.length} approved</span>
          </div>
        </div>
        <button onClick={() => setShowDoc((v) => !v)} className="btn btn-ghost" style={{ fontSize: '.78rem' }}>
          {showDoc ? 'Hide Document' : 'Show Document'}
        </button>
        <button onClick={handleExport} className="btn btn-warning" style={{ fontSize: '.8rem' }}>Export ODT</button>
      </div>

      {/* Body */}
      <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>

        {/* Left: full document viewer */}
        {showDoc && (
          <div style={{
            width: 340, flexShrink: 0,
            borderRight: '1px solid var(--border)',
            background: '#fafbfc',
            display: 'flex', flexDirection: 'column',
            overflow: 'hidden',
          }}>
            <div style={{
              padding: '.45rem .9rem',
              borderBottom: '1px solid var(--border)',
              fontSize: '.7rem', fontWeight: 600,
              color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '.06em',
              flexShrink: 0,
            }}>
              Document — {segments.length} segments
            </div>
            <div style={{ flex: 1, overflowY: 'auto', padding: '.5rem 0' }}>
              {segments.map((seg, idx) => (
                <DocRow
                  key={seg.id}
                  seg={seg}
                  idx={idx}
                  active={idx === activeIdx}
                  rowRef={idx === activeIdx ? activeRowRef : null}
                  onClick={() => handleJumpTo(idx)}
                />
              ))}
            </div>
          </div>
        )}

        {/* Right: translation panel */}
        <div style={{ flex: 1, overflow: 'auto', padding: '1.25rem 1.5rem' }}>
          {!active ? (
            <div className="card" style={{ textAlign: 'center', padding: '2.5rem', maxWidth: 480, margin: '0 auto' }}>
              <p style={{ marginBottom: '.75rem' }}>All segments approved.</p>
              <button onClick={handleExport} className="btn btn-warning">Export ODT</button>
            </div>
          ) : (
            <div style={{ maxWidth: 700 }}>
              <div style={{ marginBottom: '.75rem', display: 'flex', alignItems: 'center', gap: '.5rem' }}>
                <span className="badge badge-gray" style={{ textTransform: 'none', letterSpacing: 0, fontSize: '.75rem' }}>{active.type}</span>
                <span className="text-muted" style={{ fontSize: '.75rem' }}>segment {activeIdx + 1} of {segments.length}</span>
              </div>

              <h3 style={{ marginBottom: '.4rem', textTransform: 'none', letterSpacing: 0, fontSize: '.85rem', color: 'var(--text-muted)' }}>SOURCE</h3>
              <div className="source-box" style={{ marginBottom: '1rem' }}>{active.source}</div>

              <h3 style={{ marginBottom: '.4rem', textTransform: 'none', letterSpacing: 0, fontSize: '.85rem', color: 'var(--text-muted)' }}>TRANSLATION</h3>
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                style={{ minHeight: 140, marginBottom: '.6rem', borderColor: active.approved ? '#86efac' : undefined }}
              />
              <div className="row">
                <button onClick={handleRetranslate} disabled={streaming} className="btn btn-primary">
                  {streaming ? 'Translating…' : 'Re-translate'}
                </button>
                <button onClick={handleApprove} disabled={streaming || !draft.trim()} className="btn btn-success">Approve</button>
                <button onClick={handleSkip} disabled={streaming} className="btn btn-ghost">Skip</button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function DocRow({ seg, idx, active, rowRef, onClick }) {
  let bg = 'transparent'
  let borderLeft = '3px solid transparent'
  if (active) { bg = '#eff6ff'; borderLeft = '3px solid var(--blue)' }
  else if (seg.approved) { bg = '#f0fdf4'; borderLeft = '3px solid #86efac' }

  return (
    <div
      ref={rowRef}
      onClick={onClick}
      style={{
        padding: '.45rem .85rem',
        cursor: 'pointer',
        background: bg,
        borderLeft,
        borderBottom: '1px solid var(--border)',
        transition: 'background .1s',
      }}
      onMouseEnter={(e) => { if (!active) e.currentTarget.style.background = '#f1f5f9' }}
      onMouseLeave={(e) => { e.currentTarget.style.background = bg }}
    >
      <div style={{ display: 'flex', gap: '.4rem', alignItems: 'baseline', marginBottom: '.15rem' }}>
        <span style={{ fontSize: '.65rem', color: 'var(--text-muted)', minWidth: 20, textAlign: 'right' }}>#{idx + 1}</span>
        <span style={{ fontSize: '.65rem', color: 'var(--text-muted)' }}>{seg.type}</span>
        {seg.approved && <span style={{ fontSize: '.6rem', color: '#16a34a', marginLeft: 'auto' }}>✓</span>}
      </div>
      <div style={{
        fontSize: '.8rem',
        color: active ? 'var(--text)' : 'var(--text-muted)',
        lineHeight: 1.4,
        display: '-webkit-box',
        WebkitLineClamp: 2,
        WebkitBoxOrient: 'vertical',
        overflow: 'hidden',
      }}>
        {seg.source}
      </div>
      {seg.approved && seg.translation && (
        <div style={{
          fontSize: '.75rem',
          color: '#15803d',
          lineHeight: 1.4,
          marginTop: '.2rem',
          display: '-webkit-box',
          WebkitLineClamp: 1,
          WebkitBoxOrient: 'vertical',
          overflow: 'hidden',
        }}>
          {seg.translation}
        </div>
      )}
    </div>
  )
}
