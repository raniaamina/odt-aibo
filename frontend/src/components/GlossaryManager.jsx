import { useState, useEffect } from 'react'
import { fetchGlossary, saveGlossary } from '../api'

export default function GlossaryManager({ scope = 'global' }) {
  const [entries, setEntries] = useState([])
  const [draft, setDraft] = useState({ source: '', target: '' })

  useEffect(() => { fetchGlossary(scope).then(setEntries) }, [scope])

  async function add() {
    if (!draft.source || !draft.target) return
    const next = [...entries, draft]
    setEntries(next)
    await saveGlossary(scope, next)
    setDraft({ source: '', target: '' })
  }

  async function remove(i) {
    const next = entries.filter((_, k) => k !== i)
    setEntries(next)
    await saveGlossary(scope, next)
  }

  return (
    <div>
      <h2>Glossary ({scope})</h2>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: '0.5rem', alignItems: 'center' }}>
        {entries.map((e, i) => (
          <div key={i} style={{ display: 'contents' }}>
            <div style={{ padding: '0.4rem', border: '1px solid #eee' }}>{e.source}</div>
            <div style={{ padding: '0.4rem', border: '1px solid #eee' }}>{e.target}</div>
            <button onClick={() => remove(i)} style={{ color: '#f44336' }}>×</button>
          </div>
        ))}
        <input placeholder="source" value={draft.source} onChange={(e) => setDraft({ ...draft, source: e.target.value })} />
        <input placeholder="target" value={draft.target} onChange={(e) => setDraft({ ...draft, target: e.target.value })} />
        <button onClick={add}>Add</button>
      </div>
    </div>
  )
}
