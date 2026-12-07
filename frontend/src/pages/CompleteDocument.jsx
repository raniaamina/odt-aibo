import { useState, useEffect, useRef, useMemo } from 'react'
import { useParams, Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  startTranslation, resetSession, completeStart, completePause, completeResume,
  completeStop, approveSegment, exportTranslated, fetchSettings, fetchProviders, replaceInSession,
  downloadUrl,
} from '../api'
import AutoResizeTextarea from '../components/AutoResizeTextarea.jsx'

export default function CompleteDocument() {
  const { filename } = useParams()
  const name = decodeURIComponent(filename)
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const isMarathonUrl = searchParams.get('marathon') === '1'

  const [isMarathon, setIsMarathon] = useState(() => {
    return isMarathonUrl || sessionStorage.getItem('odt_marathon_active') === 'true'
  })
  const [marathonFiles, setMarathonFiles] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem('odt_marathon_files') || '[]')
    } catch {
      return []
    }
  })
  const [marathonIndex, setMarathonIndex] = useState(() => {
    return parseInt(sessionStorage.getItem('odt_marathon_index') || '0', 10)
  })
  const [marathonParallel, setMarathonParallel] = useState(() => {
    return parseInt(sessionStorage.getItem('odt_marathon_parallel') || '4', 10)
  })
  const [marathonNotice, setMarathonNotice] = useState(null)
  const autoStartedRef = useRef(false)
  const isAdvancingRef = useRef(false)

  const [session, setSession] = useState(null)
  const [status, setStatus] = useState('idle') // idle | running | paused | done | stopped
  const [providerReady, setProviderReady] = useState(true)
  const [sourceLang, setSourceLang] = useState('en')
  const [targetLang, setTargetLang] = useState('id')
  const [concurrency, setConcurrency] = useState(() => {
    if (isMarathonUrl || sessionStorage.getItem('odt_marathon_active') === 'true') {
      return parseInt(sessionStorage.getItem('odt_marathon_parallel') || '4', 10)
    }
    return 4
  })
  const [showFindReplace, setShowFindReplace] = useState(false)
  const [findText, setFindText] = useState('')
  const [replaceText, setReplaceText] = useState('')
  const [matchCase, setMatchCase] = useState(false)
  const [replaceMessage, setReplaceMessage] = useState(null)
  const [isReplacing, setIsReplacing] = useState(false)
  const readerRef = useRef(null)
  const findInputRef = useRef(null)

  async function loadSession() {
    const [s, provs] = await Promise.all([fetchSettings(), fetchProviders()])
    const activeProv = (provs || []).find((p) => p.id === s.active_provider)
    setProviderReady(!!activeProv && !!activeProv.model)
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

  useEffect(() => {
    autoStartedRef.current = false
    isAdvancingRef.current = false
    setMarathonNotice(null)
    loadSession()
  }, [name])

  useEffect(() => {
    if (isMarathon && marathonParallel) {
      setConcurrency(marathonParallel)
    }
  }, [isMarathon, marathonParallel])

  function stopMarathon() {
    sessionStorage.removeItem('odt_marathon_active')
    sessionStorage.removeItem('odt_marathon_files')
    sessionStorage.removeItem('odt_marathon_index')
    sessionStorage.removeItem('odt_marathon_parallel')
    setIsMarathon(false)
  }

  function advanceMarathon() {
    if (isAdvancingRef.current) return
    isAdvancingRef.current = true
    exportTranslated(name).catch(() => {})
    const nextIdx = marathonIndex + 1
    if (nextIdx < marathonFiles.length) {
      const nextFile = marathonFiles[nextIdx]
      setMarathonNotice(`✓ Selesai! Membuka "${nextFile}" (${nextIdx + 1} dari ${marathonFiles.length})...`)
      sessionStorage.setItem('odt_marathon_index', String(nextIdx))
      setMarathonIndex(nextIdx)
      setTimeout(() => {
        navigate(`/complete/${encodeURIComponent(nextFile)}?marathon=1`)
      }, 1500)
    } else {
      stopMarathon()
      setMarathonNotice(`🎉 Marathon Selesai! Semua ${marathonFiles.length} dokumen telah selesai diterjemahkan.`)
    }
  }

  useEffect(() => {
    if (!session || !isMarathon || autoStartedRef.current) return
    if (!providerReady) {
      autoStartedRef.current = true
      stopMarathon()
      setMarathonNotice('⚠ Tidak ada provider aktif. Konfigurasikan provider & model di Settings untuk menjalankan Marathon.')
      return
    }
    const pending = session.segments.filter((s) => !s.approved || !(s.translation || '').trim())
    if (pending.length > 0) {
      autoStartedRef.current = true
      startRun()
    } else {
      autoStartedRef.current = true
      advanceMarathon()
    }
  }, [session, isMarathon])

  const segments = session?.segments || []
  const approvedCount = segments.filter((s) => s.approved).length

  const { matchCount, matchingSegmentsCount } = useMemo(() => {
    if (!findText || !session?.segments) return { matchCount: 0, matchingSegmentsCount: 0 }
    try {
      const flags = matchCase ? 'g' : 'gi'
      const escaped = findText.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      const regex = new RegExp(escaped, flags)
      let total = 0
      let segs = 0
      for (const s of session.segments) {
        const text = s.translation || ''
        const matches = text.match(regex)
        if (matches && matches.length > 0) {
          total += matches.length
          segs += 1
        }
      }
      return { matchCount: total, matchingSegmentsCount: segs }
    } catch {
      return { matchCount: 0, matchingSegmentsCount: 0 }
    }
  }, [findText, matchCase, session?.segments])

  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'f' || e.key === 'F' || e.key === 'h' || e.key === 'H')) {
        e.preventDefault()
        setShowFindReplace((prev) => {
          const next = !prev
          if (next) {
            setTimeout(() => {
              findInputRef.current?.focus()
              findInputRef.current?.select()
            }, 0)
          }
          return next
        })
      } else if (e.key === 'Escape' && showFindReplace) {
        setShowFindReplace(false)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [showFindReplace])

  async function handleReset() {
    if (!confirm('Reset session? Semua terjemahan yang belum di-export akan hilang.')) return
    await resetSession(name)
    await loadSession()
  }

  async function handleReplaceAll() {
    if (!findText) return
    if (matchCount === 0) {
      alert(`Teks "${findText}" tidak ditemukan pada hasil terjemahan.`)
      return
    }
    if (!confirm(`Ganti semua ${matchCount} kata "${findText}" dengan "${replaceText}" pada ${matchingSegmentsCount} segmen?`)) {
      return
    }
    setIsReplacing(true)
    try {
      const res = await replaceInSession(name, findText, replaceText, matchCase)
      if (res?.session) {
        setSession(res.session)
      }
      setReplaceMessage(`Berhasil mengganti ${res.replaced_count} kemunculan di ${res.updated_segments} segmen.`)
      setTimeout(() => setReplaceMessage(null), 4000)
    } catch (err) {
      alert(`Gagal mengganti teks: ${err.message}`)
    } finally {
      setIsReplacing(false)
    }
  }

  if (!session) return <div className="page"><p className="text-muted">Loading...</p></div>

  async function startRun() {
    setStatus('running')
    const par = isMarathon ? marathonParallel : concurrency
    try {
      const resp = await completeStart(name, 5, par, '', { source_lang: sourceLang, target_lang: targetLang })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        throw new Error(body.detail || `Failed to start translation (HTTP ${resp.status})`)
      }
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
            const finalStatus = payload.stopped ? 'stopped' : 'done'
            setStatus(finalStatus)
            if (finalStatus === 'done' && isMarathon) {
              advanceMarathon()
            }
            return
          }
        }
      }
      setStatus('done')
      if (isMarathon) {
        advanceMarathon()
      }
    } catch (err) {
      setStatus('idle')
      if (isMarathon) stopMarathon()
      alert(err?.message || 'Batch translation failed')
    }
  }

  async function onPause() { await completePause(name); setStatus('paused') }
  async function onResume() { await completeResume(name); setStatus('running') }
  async function onStop() {
    await completeStop(name)
    setStatus('stopped')
    if (isMarathon) {
      stopMarathon()
      setMarathonNotice('⏹ Marathon dihentikan.')
    }
  }

  function onEdit(idx, newText) {
    setSession((prev) => ({
      ...prev,
      segments: prev.segments.map((s, i) => i === idx ? { ...s, translation: newText, approved: true } : s),
    }))
    approveSegment(name, segments[idx].id, newText, !!segments[idx].fuzzy)
  }

  async function onExport() {
    await exportTranslated(name)
    window.location.href = downloadUrl(name, 'odt')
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
      <div className="complete-sticky-header">
        {isMarathon && (
          <div className="marathon-banner">
            <div className="marathon-banner-info">
              <span className="marathon-pill">🏃 MARATHON</span>
              <span>Dokumen <b>{marathonIndex + 1}</b> dari <b>{marathonFiles.length}</b>: <code style={{ fontSize: '.8rem' }}>{name}</code></span>
              <span className="text-muted" style={{ fontSize: '.75rem' }}>(Paralel: {marathonParallel})</span>
            </div>
            <div className="marathon-banner-actions">
              {marathonIndex + 1 < marathonFiles.length && (
                <button
                  type="button"
                  onClick={() => {
                    onStop()
                    advanceMarathon()
                  }}
                  className="btn btn-ghost"
                  style={{ padding: '.2rem .5rem', fontSize: '.75rem' }}
                  title="Lewati dokumen ini dan buka dokumen berikutnya"
                >
                  Lewati ⏭
                </button>
              )}
              <button
                type="button"
                onClick={onStop}
                className="btn btn-danger"
                style={{ padding: '.2rem .6rem', fontSize: '.75rem' }}
                title="Hentikan seluruh proses Marathon"
              >
                ⏹ Stop Marathon
              </button>
            </div>
          </div>
        )}

        {marathonNotice && (
          <div style={{
            padding: '.35rem .75rem',
            background: '#dcfce7',
            border: '1px solid #86efac',
            borderRadius: 'var(--radius-sm)',
            fontSize: '.8rem',
            fontWeight: 600,
            color: '#15803d',
            marginBottom: '.4rem',
          }}>
            {marathonNotice}
          </div>
        )}

        <div className="row" style={{ justifyContent: 'space-between', alignItems: 'center', marginBottom: '.4rem' }}>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: '.75rem', flexWrap: 'wrap' }}>
            <h1 style={{ marginBottom: 0, fontSize: '1.35rem' }}>Complete Document</h1>
            <span className="text-muted" style={{ fontSize: '.8rem', fontFamily: 'monospace' }}>{name}</span>
          </div>
          <Link to="/" className="btn btn-ghost" style={{ padding: '.25rem .6rem' }}>← Back</Link>
        </div>

        <div className="toolbar" style={{ margin: 0, paddingBottom: '.25rem', borderBottom: 'none' }}>
          <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.4rem' }}>
            From <input list="odt-lang-presets" value={sourceLang} onChange={(e) => setSourceLang(e.target.value)} className="lang-input" />
          </label>
          <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.4rem' }}>
            To <input list="odt-lang-presets" value={targetLang} onChange={(e) => setTargetLang(e.target.value)} className="lang-input" />
          </label>
          <label style={{ flexDirection: 'row', alignItems: 'center', gap: '.4rem' }} title="Jumlah request translasi paralel bersamaan">
            Parallel <input
              type="number"
              min="1"
              max="16"
              value={concurrency}
              disabled={status === 'running' || status === 'paused'}
              onChange={(e) => setConcurrency(Math.max(1, parseInt(e.target.value) || 1))}
              className="lang-input"
              style={{ width: '48px', textAlign: 'center' }}
            />
          </label>

          {status === 'idle' && (
            <button
              onClick={startRun}
              disabled={!providerReady}
              title={!providerReady ? 'Konfigurasikan active provider & model di Settings terlebih dahulu' : undefined}
              className="btn btn-primary"
            >
              Start
            </button>
          )}
          {status === 'running' && <button onClick={onPause} className="btn btn-warning">Pause</button>}
          {status === 'paused' && <button onClick={onResume} className="btn btn-primary">Resume</button>}
          {(status === 'running' || status === 'paused') && <button onClick={onStop} className="btn btn-danger">Stop</button>}
          <button onClick={onExport} className="btn btn-success">Export ODT</button>
          {(status === 'idle' || status === 'done' || status === 'stopped') && (
            <button onClick={handleReset} className="btn btn-ghost" title="Hapus session dan mulai dari awal">Reset</button>
          )}

          <button
            onClick={() => setShowFindReplace((prev) => !prev)}
            className={`btn ${showFindReplace ? 'btn-primary' : 'btn-ghost'}`}
            title="Cari & Ganti Teks (Ctrl+F / Ctrl+H)"
          >
            🔍 Cari & Ganti
          </button>

          {statusBadge}

          <div style={{ flex: 1, minWidth: '180px' }}>
            <div className="progress-wrap">
              <progress value={approvedCount} max={segments.length} />
              <span className="text-muted" style={{ fontSize: '.75rem' }}>{approvedCount} / {segments.length}</span>
            </div>
          </div>
        </div>

        {!providerReady && (
          <div style={{
            padding: '.5rem .85rem',
            background: '#fffbeb',
            border: '1px solid #fde68a',
            borderRadius: 'var(--radius-sm)',
            marginTop: '.4rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '1rem',
            fontSize: '.82rem',
            color: '#92400e',
          }}>
            <span>
              <strong>⚠ No active provider.</strong> Set up a provider with a model in Settings to enable AI translation.
            </span>
            <Link to="/settings" className="btn btn-primary" style={{ padding: '.25rem .75rem', fontSize: '.78rem', textDecoration: 'none' }}>
              Open Settings
            </Link>
          </div>
        )}

        {showFindReplace && (
          <div className="find-replace-bar">
            <div className="find-replace-inputs">
              <div className="find-replace-field">
                <span className="find-label">Cari:</span>
                <input
                  ref={findInputRef}
                  type="text"
                  placeholder="Kata yang dicari..."
                  value={findText}
                  onChange={(e) => setFindText(e.target.value)}
                  className="find-input"
                  autoFocus
                />
              </div>
              <div className="find-replace-field">
                <span className="find-label">Ganti:</span>
                <input
                  type="text"
                  placeholder="Ganti dengan..."
                  value={replaceText}
                  onChange={(e) => setReplaceText(e.target.value)}
                  className="replace-input"
                />
              </div>
            </div>

            <div className="find-replace-controls">
              <label
                className="find-case-toggle"
                title="Match Case Replacement"
                style={{ display: 'inline-flex', flexDirection: 'row', alignItems: 'center', gap: '.35rem', cursor: 'pointer' }}
              >
                <input
                  type="checkbox"
                  checked={matchCase}
                  onChange={(e) => setMatchCase(e.target.checked)}
                  style={{ margin: 0, cursor: 'pointer' }}
                />
                <span style={{ fontWeight: 600, fontSize: '.85rem' }}>Aa</span>
              </label>

              {findText && (
                <span className={`find-match-badge ${matchCount > 0 ? 'badge-match' : 'badge-empty'}`}>
                  {matchCount > 0
                    ? `${matchCount} cocok (${matchingSegmentsCount} segmen)`
                    : 'Tidak ada'}
                </span>
              )}

              <button
                onClick={handleReplaceAll}
                disabled={!findText || matchCount === 0 || isReplacing}
                className="btn btn-warning"
                style={{ padding: '.25rem .7rem', fontSize: '.8rem' }}
              >
                {isReplacing ? 'Mengganti...' : 'Replace All'}
              </button>

              <button
                onClick={() => setShowFindReplace(false)}
                className="btn btn-ghost"
                style={{ padding: '.25rem .5rem', fontSize: '.9rem', lineHeight: 1 }}
                title="Tutup (Esc)"
              >
                ✕
              </button>
            </div>

            {replaceMessage && (
              <div className="find-replace-feedback">
                ✓ {replaceMessage}
              </div>
            )}
          </div>
        )}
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
              <AutoResizeTextarea
                value={s.translation || ''}
                minHeight={56}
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
