import { useState, useEffect, useRef, useMemo } from 'react'

const MAX_RECENT = 5

export default function ModelPicker({ value, models, testResults, disabled, placeholder, onChange }) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const wrapperRef = useRef(null)
  const inputRef = useRef(null)

  const recent = useMemo(() => {
    const entries = Object.entries(testResults || {})
      .filter(([id]) => models.includes(id))
      .map(([id, r]) => ({ id, tested_at: r?.tested_at || '' }))
      .sort((a, b) => (b.tested_at || '').localeCompare(a.tested_at || ''))
    return entries.slice(0, MAX_RECENT).map(e => e.id)
  }, [testResults, models])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return { recent, rest: models.filter(m => !recent.includes(m)) }
    const match = m => m.toLowerCase().includes(q)
    return {
      recent: recent.filter(match),
      rest: models.filter(m => !recent.includes(m) && match(m)),
    }
  }, [query, models, recent])

  useEffect(() => {
    function onDocClick(e) {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setOpen(false)
        setQuery('')
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [])

  function pick(m) {
    onChange(m)
    setOpen(false)
    setQuery('')
  }

  function handleKey(e) {
    if (e.key === 'Escape') { setOpen(false); setQuery('') }
    else if (e.key === 'Enter') {
      const all = [...filtered.recent, ...filtered.rest]
      if (all.length === 1) pick(all[0])
      else if (query && all.includes(query)) pick(query)
    }
  }

  const totalShown = filtered.recent.length + filtered.rest.length
  const totalHidden = models.length - totalShown
  const displayValue = open ? query : (value || '')
  const placeholderText = placeholder || (models.length === 0 ? '— no models —' : '— select model —')

  return (
    <div ref={wrapperRef} style={{ position: 'relative', flex: 1, minWidth: 0 }}>
      <input
        ref={inputRef}
        type="text"
        value={displayValue}
        placeholder={value || placeholderText}
        disabled={disabled}
        onFocus={() => !disabled && setOpen(true)}
        onChange={e => { setQuery(e.target.value); setOpen(true) }}
        onKeyDown={handleKey}
        style={{
          fontSize: 12,
          padding: '0.35rem 1.6rem 0.35rem 0.5rem',
          border: '1px solid var(--border, #ddd)',
          borderRadius: 4,
          width: '100%',
          background: disabled ? '#f5f5f5' : 'white',
          color: open ? '#222' : (value ? '#222' : '#888'),
          boxSizing: 'border-box',
        }}
      />
      <span style={{ position: 'absolute', right: 8, top: '50%', transform: 'translateY(-50%)', color: '#888', fontSize: 10, pointerEvents: 'none' }}>▾</span>

      {open && !disabled && (
        <div style={{
          position: 'absolute', zIndex: 50, top: 'calc(100% + 2px)', left: 0, right: 0,
          maxHeight: 280, overflowY: 'auto',
          background: 'white', border: '1px solid #ccc', borderRadius: 4,
          boxShadow: '0 4px 12px rgba(0,0,0,0.08)',
          fontSize: 12,
        }}>
          {totalShown === 0 ? (
            <div style={{ padding: '0.5rem 0.75rem', color: '#888' }}>No models match "{query}"</div>
          ) : (
            <>
              {filtered.recent.length > 0 && (
                <>
                  <div style={{ padding: '0.3rem 0.75rem', fontSize: 10, color: '#888', textTransform: 'uppercase', letterSpacing: 0.5, background: '#fafafa', borderBottom: '1px solid #eee' }}>
                    Recently tested
                  </div>
                  {filtered.recent.map(m => (
                    <ModelRow key={m} model={m} active={m === value} testResult={testResults?.[m]} onClick={() => pick(m)} />
                  ))}
                  {filtered.rest.length > 0 && (
                    <div style={{ padding: '0.3rem 0.75rem', fontSize: 10, color: '#888', textTransform: 'uppercase', letterSpacing: 0.5, background: '#fafafa', borderTop: '1px solid #eee', borderBottom: '1px solid #eee' }}>
                      All models
                    </div>
                  )}
                </>
              )}
              {filtered.rest.map(m => (
                <ModelRow key={m} model={m} active={m === value} testResult={testResults?.[m]} onClick={() => pick(m)} />
              ))}
            </>
          )}
          {query && totalHidden > 0 && (
            <div style={{ padding: '0.3rem 0.75rem', fontSize: 11, color: '#888', borderTop: '1px solid #eee', background: '#fafafa' }}>
              {totalShown} shown · {totalHidden} hidden
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function ModelRow({ model, active, testResult, onClick }) {
  return (
    <div
      onMouseDown={e => { e.preventDefault(); onClick() }}
      style={{
        padding: '0.35rem 0.75rem',
        cursor: 'pointer',
        background: active ? '#e3f2fd' : 'white',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        gap: '0.5rem',
      }}
      onMouseEnter={e => { if (!active) e.currentTarget.style.background = '#f5f5f5' }}
      onMouseLeave={e => { if (!active) e.currentTarget.style.background = 'white' }}
    >
      <span style={{ fontFamily: 'monospace', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{model}</span>
      {testResult && (
        <span style={{ fontSize: 10, color: testResult.ok ? '#2e7d32' : '#c62828', flexShrink: 0 }}>
          {testResult.ok ? `✓ ${(testResult.latency_ms / 1000).toFixed(1)}s` : '✗'}
        </span>
      )}
    </div>
  )
}
