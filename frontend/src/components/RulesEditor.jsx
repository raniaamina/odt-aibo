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
    <div>
      <h2>Rules ({scope})</h2>
      <textarea value={content} onChange={(e) => setContent(e.target.value)} style={{ width: '100%', minHeight: 200, fontFamily: 'monospace', padding: '0.5rem' }} />
      <button onClick={save}>Save</button>
      {saved && <span style={{ color: '#4caf50', marginLeft: '0.5rem' }}>Saved</span>}
    </div>
  )
}
