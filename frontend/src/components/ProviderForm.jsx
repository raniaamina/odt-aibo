import { useState } from 'react'

const TYPES = ['lmstudio', 'ollama', 'openai', 'anthropic', 'openrouter', 'googleai', 'custom']
const LOCAL_TYPES = ['lmstudio', 'ollama']

const TYPE_DEFAULTS = {
  lmstudio:   { base_url: 'http://localhost:1234' },
  ollama:     { base_url: 'http://localhost:11434' },
  openai:     { base_url: '' },
  anthropic:  { base_url: '' },
  openrouter: { base_url: '' },
  googleai:   { base_url: '' },
  custom:     { base_url: '' },
}

export default function ProviderForm({ onSave, onCancel, initial }) {
  const isEdit = !!initial
  const [form, setForm] = useState(() => initial ? { ...initial } : {
    id: crypto.randomUUID(),
    type: 'lmstudio',
    label: '',
    base_url: TYPE_DEFAULTS.lmstudio.base_url,
    api_key: '',
    model: '',
  })

  function set(key, val) { setForm(prev => ({ ...prev, [key]: val })) }

  function handleTypeChange(type) {
    setForm(prev => ({
      ...prev,
      type,
      base_url: TYPE_DEFAULTS[type]?.base_url ?? '',
      api_key: '',
      model: '',
    }))
  }

  const isLocal = LOCAL_TYPES.includes(form.type)

  return (
    <div className="card" style={{ marginBottom: '1rem' }}>
      <h3 style={{ marginBottom: '1rem', textTransform: 'none', letterSpacing: 0, fontSize: '1rem' }}>{isEdit ? 'Edit Provider' : 'Add Provider'}</h3>
      <div style={{ display: 'grid', gap: '.75rem', maxWidth: 400 }}>
        <label>
          <span>Type</span>
          <select value={form.type} onChange={e => handleTypeChange(e.target.value)} disabled={isEdit}>
            {TYPES.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label>
          <span>Label</span>
          <input value={form.label} onChange={e => set('label', e.target.value)} placeholder="My Provider" />
        </label>
        {(isLocal || form.type === 'custom') && (
          <label>
            <span>Base URL</span>
            <input value={form.base_url} onChange={e => set('base_url', e.target.value)} />
          </label>
        )}
        {!isLocal && (
          <label>
            <span>API Key</span>
            <input type="password" value={form.api_key} onChange={e => set('api_key', e.target.value)} placeholder="sk-..." />
          </label>
        )}
        {(form.type === 'custom' || form.type === 'openrouter') && (
          <label>
            <span>Model</span>
            <input value={form.model} onChange={e => set('model', e.target.value)} placeholder="model-id" />
          </label>
        )}
        <div className="row" style={{ marginTop: '.25rem' }}>
          <button onClick={() => onSave(form)} className="btn btn-primary">Save</button>
          <button onClick={onCancel} className="btn btn-ghost">Cancel</button>
        </div>
      </div>
    </div>
  )
}
