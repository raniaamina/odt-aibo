import { useState, useEffect, useRef } from 'react'
import { useParams, Link, useSearchParams } from 'react-router-dom'
import { startTranslation, liveStream, approveSegment, exportTranslated, fetchSettings, fetchProviders, downloadUrl, previewPdfUrl } from '../api'
import AutoResizeTextarea from '../components/AutoResizeTextarea.jsx'

function cleanDraft(text) {
  if (!text) return ''
  let s = text.trim()
  if ((s.startsWith('{') && s.endsWith('}')) || (s.startsWith('```') && s.includes('{'))) {
    try {
      const unquoted = s.replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '').trim()
      let parsed = null
      try {
        parsed = JSON.parse(unquoted)
      } catch {
        const jsonStyle = unquoted
          .replace(/'/g, '"')
          .replace(/\bTrue\b/g, 'true')
          .replace(/\bFalse\b/g, 'false')
          .replace(/\bNone\b/g, 'null')
        parsed = JSON.parse(jsonStyle)
      }
      if (parsed && typeof parsed === 'object') {
        const val = parsed.content || parsed.text || parsed.translation || parsed.translated || parsed.value || parsed.result
        if (typeof val === 'string' && val.trim()) return val.trim()
      }
    } catch {
      // not a dict wrapper, leave as-is
    }
  }
  return text
}

export default function LiveTranslation() {
  const { filename } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const name = decodeURIComponent(filename)
  const isReviewParam = searchParams.get('review') === 'true' || searchParams.get('mode') === 'review'
  const [reviewMode, setReviewMode] = useState(isReviewParam)
  const [session, setSession] = useState(null)
  const [activeIdx, setActiveIdx] = useState(0)
  const [draft, setDraft] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [sourceLang, setSourceLang] = useState('en')
  const [targetLang, setTargetLang] = useState('id')
  const [showDoc, setShowDoc] = useState(true)
  const [showPreview, setShowPreview] = useState(() => localStorage.getItem('odt_live_show_preview') === 'true')
  const [previewMode, setPreviewMode] = useState(() => localStorage.getItem('odt_live_preview_mode') || 'diff') // translated | source | diff
  const [previewEngine, setPreviewEngine] = useState('html') // html | libreoffice
  const [previewSyncing, setPreviewSyncing] = useState(false)
  const [isFuzzy, setIsFuzzy] = useState(false)
  const [providerReady, setProviderReady] = useState(true)
  const previewSeqRef = useRef(0)
  const refreshTimerRef = useRef(null)
  const providerReadyRef = useRef(true)
  const streamAbortRef = useRef(null)

  function togglePreview() {
    setShowPreview((v) => {
      const next = !v
      localStorage.setItem('odt_live_show_preview', String(next))
      return next
    })
  }

  function changePreviewMode(mode) {
    setPreviewMode(mode)
    localStorage.setItem('odt_live_preview_mode', mode)
  }

  function triggerSeamlessRefresh(immediate = false, engineOverride = null) {
    if (!showPreview) return
    if (refreshTimerRef.current) {
      clearTimeout(refreshTimerRef.current)
      refreshTimerRef.current = null
    }
    const eng = engineOverride || previewEngine
    const delay = immediate ? 0 : (eng === 'libreoffice' ? 900 : 80)
    setPreviewSyncing(true)
    refreshTimerRef.current = setTimeout(() => {
      previewSeqRef.current += 1
      try {
        translatedIframeRef.current?.contentWindow?.postMessage(
          { type: 'refreshContent', version: previewSeqRef.current },
          '*',
        )
      } catch {
        setPreviewSyncing(false)
      }
    }, delay)
  }

  const segmentsRef = useRef([])
  const sourceLangRef = useRef('en')
  const targetLangRef = useRef('id')
  const nameRef = useRef(name)
  const activeRowRef = useRef(null)
  const reviewModeRef = useRef(isReviewParam)
  const sourceIframeRef = useRef(null)
  const translatedIframeRef = useRef(null)

  function syncPreviewHighlight(idx = activeIdx) {
    const segs = session?.segments || segmentsRef.current
    const seg = segs?.[idx]
    if (!seg) return
    const msg = {
      type: 'highlightSegment',
      segId: seg.id,
      source: seg.source || '',
      translation: (seg.approved && seg.translation) ? seg.translation : (seg.source || ''),
      ratio: segs.length > 0 ? idx / segs.length : 0,
    }
    try {
      sourceIframeRef.current?.contentWindow?.postMessage(msg, '*')
    } catch {}
    try {
      translatedIframeRef.current?.contentWindow?.postMessage(msg, '*')
    } catch {}
  }

  useEffect(() => {
    if (!showPreview || !session?.segments?.[activeIdx]) return
    syncPreviewHighlight(activeIdx)
  }, [activeIdx, showPreview, previewMode, previewEngine, session])

  function abortActiveStream() {
    if (streamAbortRef.current) {
      streamAbortRef.current.abort()
      streamAbortRef.current = null
    }
    setStreaming(false)
  }

  function toggleReviewMode(val) {
    setReviewMode(val)
    reviewModeRef.current = val
    if (val) {
      abortActiveStream()
      setSearchParams({ review: 'true' }, { replace: true })
    } else {
      setSearchParams({}, { replace: true })
      const seg = segmentsRef.current[activeIdx]
      if (seg && !seg.approved && !draft.trim() && providerReadyRef.current) {
        streamSegment(segmentsRef.current, activeIdx)
      }
    }
  }

  useEffect(() => {
    (async () => {
      const [s, provs] = await Promise.all([fetchSettings(), fetchProviders()])
      const activeProv = (provs || []).find((p) => p.id === s.active_provider)
      const isReady = !!activeProv && !!activeProv.model
      setProviderReady(isReady)
      providerReadyRef.current = isReady
      const sl = s.source_lang || 'en'
      const tl = s.target_lang || 'id'
      setSourceLang(sl); sourceLangRef.current = sl
      setTargetLang(tl); targetLangRef.current = tl
      if (s.preview_engine) setPreviewEngine(s.preview_engine)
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
      const targetIdx = firstPending >= 0 ? firstPending : 0
      if (ses.segments.length > 0) {
        setActiveIdx(targetIdx)
        goToSegment(ses.segments, targetIdx, sl, tl)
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
    abortActiveStream()
    setIsFuzzy(!!seg.fuzzy)
    if (seg.approved || seg.translation) {
      setDraft(cleanDraft(seg.translation || ''))
    } else if (reviewModeRef.current || !providerReadyRef.current) {
      setDraft('')
    } else {
      streamSegment(segs, idx, sl ?? sourceLangRef.current, tl ?? targetLangRef.current)
    }
  }

  async function streamSegment(segs, idx, sl, tl) {
    const seg = segs[idx]
    if (!seg) return
    abortActiveStream()
    const ctrl = new AbortController()
    streamAbortRef.current = ctrl
    setStreaming(true)
    setDraft('')
    try {
      const resp = await liveStream(
        nameRef.current, seg.id, seg.source, '',
        { source_lang: sl ?? sourceLangRef.current, target_lang: tl ?? targetLangRef.current },
        ctrl.signal,
      )
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        throw new Error(body.detail || `Streaming failed (HTTP ${resp.status})`)
      }
      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buf = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        if (ctrl.signal.aborted) return
        buf += decoder.decode(value, { stream: true })
        const parts = buf.split('\n\n')
        buf = parts.pop()
        for (const p of parts) {
          if (!p.startsWith('data:')) continue
          const payload = JSON.parse(p.slice(5).trim())
          if (payload.token) setDraft((d) => d + payload.token)
          if (payload.done) {
            setDraft((d) => cleanDraft(d))
            return
          }
          if (payload.error) {
            alert(payload.error)
            return
          }
        }
      }
      setDraft((d) => cleanDraft(d))
    } catch (err) {
      if (err?.name === 'AbortError' || ctrl.signal.aborted) return
      alert(err?.message || 'Translation stream failed')
    } finally {
      if (streamAbortRef.current === ctrl) {
        streamAbortRef.current = null
        setStreaming(false)
      }
    }
  }

  async function handleApprove() {
    const cleaned = cleanDraft(draft)
    if (!cleaned.trim()) return
    const segs = segmentsRef.current
    const seg = segs[activeIdx]
    await approveSegment(name, seg.id, cleaned, isFuzzy)
    const updated = segs.map((s, i) =>
      i === activeIdx ? { ...s, translation: cleaned, approved: true, fuzzy: isFuzzy } : s
    )
    segmentsRef.current = updated
    setSession((prev) => ({ ...prev, segments: updated }))
    if (showPreview) {
      triggerSeamlessRefresh(false)
    }

    let nextIdx = reviewModeRef.current
      ? activeIdx + 1
      : updated.findIndex((x, i) => i > activeIdx && !x.approved)
    if (nextIdx < 0 && activeIdx + 1 < updated.length) {
      nextIdx = activeIdx + 1
    }

    if (nextIdx >= 0 && nextIdx < updated.length) {
      setActiveIdx(nextIdx)
      setIsFuzzy(!!updated[nextIdx]?.fuzzy)
      goToSegment(updated, nextIdx)
    } else {
      // Already on the last segment — keep the approved translation visible
      setDraft(cleaned)
    }
  }

  function handleSkip() {
    const segs = segmentsRef.current
    let nextIdx = reviewModeRef.current
      ? activeIdx + 1
      : segs.findIndex((x, i) => i > activeIdx && !x.approved)
    if (nextIdx < 0 && activeIdx + 1 < segs.length) {
      nextIdx = activeIdx + 1
    }
    if (nextIdx >= 0 && nextIdx < segs.length) {
      setActiveIdx(nextIdx)
      goToSegment(segs, nextIdx)
    }
  }

  function handleJumpTo(idx) {
    const segs = segmentsRef.current
    abortActiveStream()
    setActiveIdx(idx)
    setIsFuzzy(!!segs[idx]?.fuzzy)
    setDraft(segs[idx]?.translation || '')
    // Don't auto-stream in review mode, when no active provider is ready, or if segment already has translation/approved
    if (!reviewModeRef.current && providerReadyRef.current && !segs[idx]?.approved && !segs[idx]?.translation) {
      streamSegment(segs, idx)
    }
  }

  const handleJumpToRef = useRef(handleJumpTo)
  handleJumpToRef.current = handleJumpTo

  useEffect(() => {
    const tokRe = /[\p{L}\p{N}]+/gu
    function tokenizeNorm(str) {
      return (str || '').toLowerCase().match(tokRe) || []
    }
    function maxContiguousOverlap(a, b) {
      if (!a.length || !b.length) return 0
      let best = 0
      for (let i = 0; i < a.length; i++) {
        for (let j = 0; j < b.length; j++) {
          if (a[i] !== b[j]) continue
          let k = 0
          while (i + k < a.length && j + k < b.length && a[i + k] === b[j + k]) k++
          if (k > best) best = k
        }
      }
      return best
    }

    function onPreviewMessage(event) {
      const data = event.data
      if (!data) return
      if (data.type === 'previewSyncStatus') {
        setPreviewSyncing(!!data.syncing)
        return
      }
      const segs = segmentsRef.current
      if (!segs || !segs.length) return

      if (data.type === 'selectSegment' && data.segId) {
        const idx = segs.findIndex((s) => s.id === data.segId)
        if (idx >= 0) handleJumpToRef.current(idx)
        return
      }

      if (data.type === 'selectSegmentByText' && data.phraseText) {
        const pToks = tokenizeNorm(data.phraseText)
        if (!pToks.length) return
        const clicked = data.clickedWord || ''
        const ratio = data.ratio || 0

        let bestIdx = -1
        let bestScore = -1

        for (let i = 0; i < segs.length; i++) {
          const s = segs[i]
          const txt = data.kind === 'source'
            ? (s.source || '')
            : ((s.approved && s.translation) ? s.translation : (s.source || ''))
          const sToks = tokenizeNorm(txt)
          if (!sToks.length) continue

          const overlap = maxContiguousOverlap(pToks, sToks)
          if (overlap === 0) continue

          const phraseCov = overlap / pToks.length
          const segCov = overlap / sToks.length
          const hasWord = clicked && sToks.includes(clicked) ? 0.25 : 0
          const posDist = Math.abs((i / segs.length) - ratio)
          const score = phraseCov * 2.0 + segCov * 1.2 + hasWord - posDist * 0.4
          if (score > bestScore) {
            bestScore = score
            bestIdx = i
          }
        }

        if (bestIdx >= 0) {
          handleJumpToRef.current(bestIdx)
        }
      }
    }

    window.addEventListener('message', onPreviewMessage)
    return () => {
      window.removeEventListener('message', onPreviewMessage)
      if (refreshTimerRef.current) clearTimeout(refreshTimerRef.current)
      abortActiveStream()
    }
  }, [])

  function handleRetranslate() {
    streamSegment(segmentsRef.current, activeIdx)
  }

  async function handleExport() {
    await exportTranslated(name)
    window.location.href = downloadUrl(name, 'odt')
  }

  if (!session) return <div className="page"><p className="text-muted">Loading...</p></div>

  const segments = session.segments
  const active = segments[activeIdx]
  const approvedCount = segments.filter((s) => s.approved).length

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 50px)' }}>

      {/* Top bar */}
      <div style={{ padding: '.6rem 1.25rem', borderBottom: '1px solid var(--border)', background: 'var(--surface)', display: 'flex', alignItems: 'center', gap: '.75rem', flexShrink: 0 }}>
        <Link to="/" className="btn btn-ghost" style={{ padding: '.3rem .7rem' }}>← Back</Link>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem', flexWrap: 'wrap' }}>
          <span style={{ fontWeight: 600, fontSize: '.9rem' }}>{reviewMode ? 'Live Review' : 'Live Translation'}</span>
          <span className="text-muted" style={{ fontSize: '.8rem', fontFamily: 'monospace' }}>{name}</span>
          {reviewMode ? (
            <span className="badge badge-orange" style={{ fontSize: '.68rem' }}>REVIEW MODE</span>
          ) : (
            <span className="badge badge-green" style={{ fontSize: '.68rem' }}>LIVE TRANSLATE</span>
          )}
        </div>
        <div style={{ flex: 1 }} />
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.35rem', fontSize: '.8rem' }}>
          From <input list="odt-lang-presets" value={sourceLang} onChange={(e) => { setSourceLang(e.target.value); sourceLangRef.current = e.target.value }} className="lang-input" style={{ width: 48 }} />
        </label>
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.35rem', fontSize: '.8rem' }}>
          To <input list="odt-lang-presets" value={targetLang} onChange={(e) => { setTargetLang(e.target.value); targetLangRef.current = e.target.value }} className="lang-input" style={{ width: 48 }} />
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
        <button
          onClick={togglePreview}
          className={`btn ${showPreview ? 'btn-primary' : 'btn-ghost'}`}
          style={{ fontSize: '.78rem' }}
          title="Tampilkan atau sembunyikan preview ODT asli di sebelah kanan"
        >
          {showPreview ? 'Hide Preview' : 'Show Preview'}
        </button>
        <button onClick={handleExport} className="btn btn-warning" style={{ fontSize: '.8rem' }}>Export ODT</button>
      </div>

      {/* Top bar ends */}
      {!providerReady && !reviewMode && (
        <div style={{
          padding: '.5rem 1.25rem',
          background: '#fffbeb',
          borderBottom: '1px solid #fde68a',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '1rem',
          fontSize: '.82rem',
          color: '#92400e',
          flexShrink: 0,
        }}>
          <span>
            <strong>⚠ No active provider.</strong> Set up a provider with a model in Settings to enable AI translation.
          </span>
          <Link to="/settings" className="btn btn-primary" style={{ padding: '.25rem .75rem', fontSize: '.78rem', textDecoration: 'none' }}>
            Open Settings
          </Link>
        </div>
      )}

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

        {/* Center: translation panel */}
        <div style={{
          flex: showPreview ? '1 1 380px' : 1,
          minWidth: showPreview ? 340 : undefined,
          overflow: 'auto',
          padding: '1.25rem 1.5rem',
        }}>
          {!active ? (
            <div className="card" style={{ textAlign: 'center', padding: '2.5rem', maxWidth: 480, margin: '0 auto' }}>
              <p style={{ marginBottom: '.75rem' }}>All segments approved.</p>
              <button onClick={handleExport} className="btn btn-warning">Export ODT</button>
            </div>
          ) : (
            <div style={{ maxWidth: 700 }}>
              <div style={{ marginBottom: '.75rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
                  <span className="badge badge-gray" style={{ textTransform: 'none', letterSpacing: 0, fontSize: '.75rem' }}>{active.type}</span>
                  <span className="text-muted" style={{ fontSize: '.75rem' }}>segment {activeIdx + 1} of {segments.length}</span>
                </div>

                <label
                  className="checkbox-label"
                  style={{
                    display: 'inline-flex',
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: '.45rem',
                    cursor: 'pointer',
                    fontSize: '.82rem',
                    userSelect: 'none',
                    fontWeight: 600,
                    color: reviewMode ? 'var(--blue)' : 'var(--text-muted)',
                  }}
                  title="Dalam Review Mode, LLM tidak dipanggil otomatis saat membuka atau berpindah segmen"
                >
                  <input
                    type="checkbox"
                    checked={reviewMode}
                    onChange={(e) => toggleReviewMode(e.target.checked)}
                    style={{
                      cursor: 'pointer',
                      width: '15px',
                      height: '15px',
                      margin: 0,
                    }}
                  />
                  <span>Review mode</span>
                </label>
              </div>

              <h3 style={{ marginBottom: '.4rem', textTransform: 'none', letterSpacing: 0, fontSize: '.85rem', color: 'var(--text-muted)' }}>SOURCE</h3>
              <div className="source-box" style={{ marginBottom: '1rem' }}>{active.source}</div>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '.4rem' }}>
                <h3 style={{ margin: 0, textTransform: 'none', letterSpacing: 0, fontSize: '.85rem', color: 'var(--text-muted)' }}>TRANSLATION</h3>
                <label
                  className="checkbox-label"
                  style={{
                    display: 'inline-flex',
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: '.45rem',
                    cursor: 'pointer',
                    fontSize: '.8rem',
                    userSelect: 'none',
                    fontWeight: 500,
                    color: isFuzzy ? '#b45309' : 'var(--text-muted)',
                  }}
                >
                  <input
                    type="checkbox"
                    checked={isFuzzy}
                    onChange={(e) => setIsFuzzy(e.target.checked)}
                    style={{
                      cursor: 'pointer',
                      width: '15px',
                      height: '15px',
                      margin: 0,
                      accentColor: '#eab308',
                    }}
                  />
                  <span style={{ color: isFuzzy ? '#b45309' : 'var(--text-muted)', fontSize: '.8rem' }}>Mark as fuzzy</span>
                </label>
              </div>
              <AutoResizeTextarea
                value={draft}
                minHeight={84}
                onChange={(e) => setDraft(e.target.value)}
                style={{
                  marginBottom: '.6rem',
                  borderColor: isFuzzy ? '#facc15' : (active.approved ? (active.fuzzy ? '#facc15' : '#86efac') : undefined),
                  backgroundColor: isFuzzy ? '#fefce8' : undefined,
                }}
              />
              <div className="row">
                <button
                  onClick={handleRetranslate}
                  disabled={streaming || !providerReady}
                  title={!providerReady ? 'Konfigurasikan active provider & model di Settings terlebih dahulu' : undefined}
                  className="btn btn-primary"
                >
                  {streaming ? 'Translating…' : 'Re-translate'}
                </button>
                <button
                  onClick={handleApprove}
                  disabled={streaming || !draft.trim()}
                  className={`btn ${isFuzzy ? 'btn-warning' : 'btn-success'}`}
                  style={isFuzzy ? { background: '#eab308', borderColor: '#ca8a04', color: '#713f12', fontWeight: 600 } : undefined}
                >
                  {isFuzzy ? 'Set as Fuzzy' : 'Approve'}
                </button>
                <button onClick={handleSkip} disabled={streaming} className="btn btn-ghost">Skip</button>
              </div>
            </div>
          )}
        </div>

        {/* Right: real ODT rendered preview / side-by-side diff */}
        {showPreview && (
          <div style={{
            flex: '1.4 1 520px',
            minWidth: 400,
            borderLeft: '1px solid var(--border)',
            background: '#f8fafc',
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
          }}>
            <div style={{
              padding: '.4rem .8rem',
              borderBottom: '1px solid var(--border)',
              background: 'var(--surface)',
              display: 'flex',
              alignItems: 'center',
              gap: '.5rem',
              flexShrink: 0,
              flexWrap: 'wrap',
            }}>
              <span style={{ fontSize: '.72rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '.05em' }}>
                ODT Preview
              </span>
              <div style={{ display: 'flex', gap: '.25rem', marginLeft: '.25rem' }}>
                {[
                  { id: 'diff', label: 'Diff (Sebelahan)' },
                  { id: 'translated', label: 'Terjemahan' },
                  { id: 'source', label: 'Teks Sumber' },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => changePreviewMode(opt.id)}
                    className={`btn ${previewMode === opt.id ? 'btn-primary' : 'btn-ghost'}`}
                    style={{ padding: '.2rem .55rem', fontSize: '.72rem' }}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
              <div style={{ flex: 1 }} />
              {previewSyncing && (
                <span className="text-muted" style={{ fontSize: '.7rem' }}>Syncing…</span>
              )}
              <div style={{ display: 'flex', gap: '.2rem', alignItems: 'center' }} title="Pilih engine render preview">
                {[
                  { id: 'html', label: 'HTML' },
                  { id: 'libreoffice', label: 'LibreOffice 1:1' },
                ].map((eng) => (
                  <button
                    key={eng.id}
                    type="button"
                    onClick={() => { setPreviewEngine(eng.id); setPreviewSyncing(false) }}
                    className={`btn ${previewEngine === eng.id ? 'btn-primary' : 'btn-ghost'}`}
                    style={{ padding: '.2rem .5rem', fontSize: '.7rem' }}
                  >
                    {eng.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => triggerSeamlessRefresh(true)}
                className="btn btn-ghost"
                style={{ padding: '.2rem .55rem', fontSize: '.72rem' }}
                title="Render ulang preview ODT terbaru"
              >
                ↻ Refresh
              </button>
            </div>

            <div style={{ flex: 1, display: 'flex', overflow: 'hidden', gap: '2px', background: 'var(--border)' }}>
              {(previewMode === 'source' || previewMode === 'diff') && (
                <div style={{ flex: 1, display: 'flex', flexDirection: 'column', background: '#fff', overflow: 'hidden' }}>
                  {previewMode === 'diff' && (
                    <div style={{ padding: '.25rem .6rem', fontSize: '.7rem', fontWeight: 600, background: '#f1f5f9', color: 'var(--text-muted)', borderBottom: '1px solid var(--border)' }}>
                      Teks Sumber
                    </div>
                  )}
                  <iframe
                    ref={sourceIframeRef}
                    key={`source-${previewEngine}`}
                    title="Source ODT Preview"
                    src={previewPdfUrl(name, 'source', 0, '', previewEngine)}
                    onLoad={() => syncPreviewHighlight(activeIdx)}
                    style={{ width: '100%', height: '100%', border: 'none' }}
                  />
                </div>
              )}

              {(previewMode === 'translated' || previewMode === 'diff') && (
                <div style={{ flex: 1, display: 'flex', flexDirection: 'column', background: '#fff', overflow: 'hidden' }}>
                  {previewMode === 'diff' && (
                    <div style={{ padding: '.25rem .6rem', fontSize: '.7rem', fontWeight: 600, background: '#f0fdf4', color: '#15803d', borderBottom: '1px solid var(--border)' }}>
                      Terjemahan (Real ODT)
                    </div>
                  )}
                  <iframe
                    ref={translatedIframeRef}
                    key={`translated-${previewEngine}`}
                    title="Translated ODT Preview"
                    src={previewPdfUrl(name, 'translated', 0, '', previewEngine)}
                    onLoad={() => syncPreviewHighlight(activeIdx)}
                    style={{ width: '100%', height: '100%', border: 'none' }}
                  />
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

function DocRow({ seg, idx, active, rowRef, onClick }) {
  let bg = 'transparent'
  let borderLeft = '3px solid transparent'
  if (active) {
    bg = '#eff6ff'
    borderLeft = '3px solid var(--blue)'
  } else if (seg.approved) {
    if (seg.fuzzy) {
      bg = '#fefce8'
      borderLeft = '3px solid #facc15'
    } else {
      bg = '#f0fdf4'
      borderLeft = '3px solid #86efac'
    }
  }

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
      onMouseEnter={(e) => { if (!active) e.currentTarget.style.background = seg.fuzzy ? '#fef9c3' : '#f1f5f9' }}
      onMouseLeave={(e) => { e.currentTarget.style.background = bg }}
    >
      <div style={{ display: 'flex', gap: '.4rem', alignItems: 'baseline', marginBottom: '.15rem' }}>
        <span style={{ fontSize: '.65rem', color: 'var(--text-muted)', minWidth: 20, textAlign: 'right' }}>#{idx + 1}</span>
        <span style={{ fontSize: '.65rem', color: 'var(--text-muted)' }}>{seg.type}</span>
        {seg.approved && (
          <span style={{ fontSize: '.65rem', marginLeft: 'auto', display: 'flex', gap: '.3rem', alignItems: 'center' }}>
            {seg.fuzzy && (
              <span style={{
                background: '#fef08a',
                color: '#854d0e',
                padding: '0 4px',
                borderRadius: '3px',
                fontSize: '.62rem',
                fontWeight: 600,
              }}>
                fuzzy
              </span>
            )}
            <span style={{ color: seg.fuzzy ? '#ca8a04' : '#16a34a' }}>✓</span>
          </span>
        )}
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
          color: seg.fuzzy ? '#854d0e' : '#15803d',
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
