import { useState } from 'react'
import { saveProvider, deleteProvider, fetchModels, setProviderModel, setActiveProvider } from '../api'

const TYPES = ['openai', 'anthropic', 'googleai', 'openrouter', 'ollama', 'lmstudio', 'custom']

export default function ProviderForm({ providers, activeId, onChange }) {
  const [draft, setDraft] = useState({ id: '', type: 'openai', label: '', base_url: '', api_key: '', model: '' })

  async function add() {
    if (!draft.id || !draft.label) return alert('id and label required')
    await saveProvider(draft)
    onChange()
    setDraft({ id: '', type: 'openai', label: '', base_url: '', api_key: '', model: '' })
  }

  async function del(id) {
    if (!confirm(`Delete provider ${id}?`)) return
    await deleteProvider(id)
    onChange()
  }

  async function refreshModels(id) {
    const r = await fetchModels(id)
    if (r.models) alert(`Models: ${r.models.join(', ')}`)
    else alert('Failed')
  }

  async function activate(id) {
    await setActiveProvider(id)
    onChange()
  }

  async function pickModel(id, current) {
    const m = prompt('Model id', current || '')
    if (m == null) return
    await setProviderModel(id, m)
    onChange()
  }

  return (
    <div>
      <h2>Providers</h2>
      {providers.map((p) => (
        <div key={p.id} style={{ padding: '0.5rem', border: '1px solid #eee', borderRadius: 4, marginBottom: '0.5rem' }}>
          <strong>{p.label}</strong> <span style={{ color: '#999', fontSize: 12 }}>({p.type})</span>
          {activeId === p.id && <span style={{ color: '#4caf50', marginLeft: 8 }}>● active</span>}
          <div style={{ fontSize: 12, color: '#666' }}>model: {p.model || '(none)'}</div>
          <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem' }}>
            <button onClick={() => activate(p.id)}>Set Active</button>
            <button onClick={() => pickModel(p.id, p.model)}>Set Model</button>
            <button onClick={() => refreshModels(p.id)}>List Models</button>
            <button onClick={() => del(p.id)} style={{ color: '#f44336' }}>Delete</button>
          </div>
        </div>
      ))}

      <h3>Add Provider</h3>
      <div style={{ display: 'grid', gap: '0.5rem', gridTemplateColumns: '1fr 1fr' }}>
        <input placeholder="id (unique)" value={draft.id} onChange={(e) => setDraft({ ...draft, id: e.target.value })} />
        <select value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value })}>
          {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        <input placeholder="label" value={draft.label} onChange={(e) => setDraft({ ...draft, label: e.target.value })} />
        <input placeholder="base_url (optional)" value={draft.base_url} onChange={(e) => setDraft({ ...draft, base_url: e.target.value })} />
        <input placeholder="api_key (optional)" value={draft.api_key} onChange={(e) => setDraft({ ...draft, api_key: e.target.value })} />
        <input placeholder="model" value={draft.model} onChange={(e) => setDraft({ ...draft, model: e.target.value })} />
      </div>
      <button onClick={add} style={{ marginTop: '0.5rem' }}>Add</button>
    </div>
  )
}
