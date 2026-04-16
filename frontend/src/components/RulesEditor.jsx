import { useState, useEffect } from 'react'
import { fetchRules, saveRules } from '../api'

export default function RulesEditor({ scope = 'global' }) {
  const [content, setContent] = useState('')
  const [saved, setSaved] = useState(false)

  useEffect(() => { fetchRules(scope).then((r) => setContent(r.content || '')) }, [scope])

  async function save() {
    await saveRules(scope, content)
    setSaved(true)
    setTimeout(() => setSaved(false), 1500)
  }

  return (
    <div className="card">
      <h2>Translation Rules <span className="text-muted" style={{ fontWeight: 400 }}>({scope})</span></h2>
      <p className="text-muted" style={{ fontSize: '.8rem', marginBottom: '.75rem' }}>Markdown-formatted rules passed to the AI in every translation prompt.</p>
      <textarea
        value={content}
        onChange={(e) => setContent(e.target.value)}
        style={{ minHeight: 180, fontFamily: 'monospace', fontSize: '.85rem', marginBottom: '.75rem' }}
      />
      <div className="row">
        <button onClick={save} className="btn btn-primary">Save Rules</button>
        {saved && <span className="text-success">✓ Saved</span>}
      </div>
    </div>
  )
}
