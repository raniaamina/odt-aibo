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
    <div className="card">
      <h2>Glossary <span className="text-muted" style={{ fontWeight: 400 }}>({scope})</span></h2>

      <div className="glossary-grid">
        <div className="glossary-cell glossary-header">Source</div>
        <div className="glossary-cell glossary-header">Target</div>
        <div className="glossary-cell glossary-header"></div>

        {entries.map((e, i) => (
          <div key={i} style={{ display: 'contents' }}>
            <div className="glossary-cell">{e.source}</div>
            <div className="glossary-cell">{e.target}</div>
            <div className="glossary-cell">
              <button onClick={() => remove(i)} className="btn btn-danger" style={{ padding: '.2rem .5rem' }}>×</button>
            </div>
          </div>
        ))}

        <div className="glossary-cell" style={{ padding: '.4rem' }}>
          <input placeholder="source term" value={draft.source} onChange={(e) => setDraft({ ...draft, source: e.target.value })} />
        </div>
        <div className="glossary-cell" style={{ padding: '.4rem' }}>
          <input placeholder="target term" value={draft.target} onChange={(e) => setDraft({ ...draft, target: e.target.value })} />
        </div>
        <div className="glossary-cell">
          <button onClick={add} className="btn btn-primary" style={{ padding: '.2rem .75rem' }}>Add</button>
        </div>
      </div>
    </div>
  )
}
