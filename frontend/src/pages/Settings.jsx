import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  fetchProviders, saveProvider, deleteProvider, setActiveProvider,
  setProviderModel, fetchModels, fetchSettings, saveSettings,
} from '../api'
import ProviderForm from '../components/ProviderForm.jsx'
import GlossaryManager from '../components/GlossaryManager.jsx'
import RulesEditor from '../components/RulesEditor.jsx'

const TABS = [
  { id: 'providers', label: 'Providers' },
  { id: 'glossary',  label: 'Glossary' },
  { id: 'rules',     label: 'Rules' },
  { id: 'general',   label: 'General' },
]

export default function Settings() {
  const qc = useQueryClient()
  const [tab, setTab] = useState('providers')
  const [showForm, setShowForm] = useState(false)
  const [modelMap, setModelMap] = useState({})
  const [loadingModels, setLoadingModels] = useState({})
  const [general, setGeneral] = useState({ source_lang: 'en', target_lang: 'id', tone: 'formal', include_headers_footers: false, include_footnotes: false, include_captions: false, preview_engine: 'html' })
  const [generalSaved, setGeneralSaved] = useState(false)

  const { data: providers = [] } = useQuery({ queryKey: ['providers'], queryFn: fetchProviders })
  const { data: settingsData } = useQuery({ queryKey: ['settings'], queryFn: fetchSettings })

  useEffect(() => {
    if (settingsData) setGeneral(settingsData)
  }, [settingsData])

  const saveMutation = useMutation({
    mutationFn: saveProvider,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['providers'] }); setShowForm(false) },
  })
  const deleteMutation = useMutation({
    mutationFn: deleteProvider,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['providers'] }),
  })
  const activeMutation = useMutation({
    mutationFn: setActiveProvider,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['providers'] }),
  })

  async function handleLoadModels(p) {
    setLoadingModels(prev => ({ ...prev, [p.id]: true }))
    try {
      const { models } = await fetchModels(p.id)
      setModelMap(prev => ({ ...prev, [p.id]: models || [] }))
    } finally {
      setLoadingModels(prev => ({ ...prev, [p.id]: false }))
    }
  }

  async function handleSelectModel(providerId, model) {
    await setProviderModel(providerId, model)
    qc.invalidateQueries({ queryKey: ['providers'] })
  }

  async function handleSaveGeneral() {
    await saveSettings({
      source_lang: general.source_lang,
      target_lang: general.target_lang,
      tone: general.tone,
      include_headers_footers: general.include_headers_footers,
      include_footnotes: general.include_footnotes,
      include_captions: general.include_captions,
      preview_engine: general.preview_engine || 'html',
    })
    qc.invalidateQueries({ queryKey: ['settings'] })
    setGeneralSaved(true)
    setTimeout(() => setGeneralSaved(false), 2000)
  }

  const activeId = settingsData?.active_provider

  return (
    <div className="page">
      <h1 style={{ marginBottom: '1.25rem' }}>Settings</h1>

      {/* Tabs */}
      <div style={{ display: 'flex', gap: 0, borderBottom: '1px solid var(--border)', marginBottom: '1.5rem' }}>
        {TABS.map(t => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            style={{
              border: 'none',
              background: 'none',
              padding: '.5rem 1.1rem',
              cursor: 'pointer',
              fontSize: '.875rem',
              fontWeight: tab === t.id ? 600 : 400,
              color: tab === t.id ? 'var(--blue)' : 'var(--text-muted)',
              borderBottom: tab === t.id ? '2px solid var(--blue)' : '2px solid transparent',
              marginBottom: -1,
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Providers */}
      {tab === 'providers' && (
        <div className="stack">
          {showForm
            ? <ProviderForm onSave={p => saveMutation.mutate(p)} onCancel={() => setShowForm(false)} />
            : <button onClick={() => setShowForm(true)} className="btn btn-primary" style={{ alignSelf: 'flex-start' }}>+ Add Provider</button>
          }

          {providers.length === 0 && (
            <p className="text-muted">No providers configured. Add one to start translating.</p>
          )}

          {providers.map(p => (
            <div key={p.id} className={`provider-card${p.id === activeId ? ' active' : ''}`}>
              <div className="provider-card-header">
                <strong>{p.label || p.type}</strong>
                <span className="badge badge-gray">{p.type}</span>
                {p.id === activeId && <span className="badge badge-blue">active</span>}
              </div>
              {p.base_url && <div className="text-muted" style={{ fontSize: '.8rem' }}>{p.base_url}</div>}

              {/* Model selector — shown after loading */}
              {modelMap[p.id] && (
                <div style={{ marginTop: '.5rem' }}>
                  <select
                    value={p.model || ''}
                    onChange={e => handleSelectModel(p.id, e.target.value)}
                    style={{ maxWidth: 320 }}
                  >
                    <option value="">— select model —</option>
                    {modelMap[p.id].map(m => <option key={m} value={m}>{m}</option>)}
                  </select>
                </div>
              )}
              {/* Current model (before loading list) */}
              {!modelMap[p.id] && p.model && (
                <div className="text-muted" style={{ fontSize: '.8rem', marginTop: '.25rem' }}>model: {p.model}</div>
              )}

              <div className="provider-card-actions">
                <button onClick={() => activeMutation.mutate(p.id)} className="btn btn-success">Set Active</button>
                <button
                  onClick={() => handleLoadModels(p)}
                  disabled={loadingModels[p.id]}
                  className="btn btn-ghost"
                >
                  {loadingModels[p.id] ? 'Loading…' : 'Load Models'}
                </button>
                <button onClick={() => deleteMutation.mutate(p.id)} className="btn btn-danger">Delete</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Glossary */}
      {tab === 'glossary' && (
        <div>
          <p className="text-muted" style={{ marginBottom: '1rem' }}>Terms used consistently across all translations.</p>
          <GlossaryManager scope="global" />
        </div>
      )}

      {/* Rules */}
      {tab === 'rules' && (
        <div>
          <p className="text-muted" style={{ marginBottom: '1rem' }}>Applied to every translation. Write plain text or Markdown.</p>
          <RulesEditor scope="global" />
        </div>
      )}

      {/* General */}
      {tab === 'general' && (
        <div className="card" style={{ maxWidth: 420 }}>
          <h2 style={{ marginBottom: '1rem' }}>Translation Defaults</h2>
          <div style={{ display: 'grid', gap: '.75rem', marginBottom: '1rem' }}>
            <label>
              <span>Source Language</span>
              <input value={general.source_lang || ''} onChange={e => setGeneral(p => ({ ...p, source_lang: e.target.value }))} />
            </label>
            <label>
              <span>Target Language</span>
              <input value={general.target_lang || ''} onChange={e => setGeneral(p => ({ ...p, target_lang: e.target.value }))} />
            </label>
            <label>
              <span>Tone</span>
              <select value={general.tone || 'formal'} onChange={e => setGeneral(p => ({ ...p, tone: e.target.value }))}>
                <option value="formal">Formal</option>
                <option value="casual">Casual</option>
              </select>
            </label>
          </div>

          <h3 style={{ marginBottom: '.5rem' }}>Optional Elements</h3>
          <div style={{ display: 'grid', gap: '.4rem', marginBottom: '1rem' }}>
            <label className="checkbox-label">
              <input type="checkbox" checked={!!general.include_headers_footers} onChange={e => setGeneral(p => ({ ...p, include_headers_footers: e.target.checked }))} />
              Include Headers &amp; Footers
            </label>
            <label className="checkbox-label">
              <input type="checkbox" checked={!!general.include_footnotes} onChange={e => setGeneral(p => ({ ...p, include_footnotes: e.target.checked }))} />
              Include Footnotes
            </label>
            <label className="checkbox-label">
              <input type="checkbox" checked={!!general.include_captions} onChange={e => setGeneral(p => ({ ...p, include_captions: e.target.checked }))} />
              Include Image Captions
            </label>
          </div>

          <h3 style={{ marginBottom: '.5rem' }}>ODT Preview Engine</h3>
          <div style={{ display: 'grid', gap: '.45rem', marginBottom: '1.1rem' }}>
            <label>
              <select
                value={general.preview_engine || 'html'}
                onChange={e => setGeneral(p => ({ ...p, preview_engine: e.target.value }))}
              >
                <option value="html">Native HTML / Python (Instan + Sorot Segmen)</option>
                <option value="libreoffice">LibreOffice PDF (1:1 Akurat Sesuai Writer)</option>
              </select>
            </label>
            <span className="text-muted" style={{ fontSize: '.76rem' }}>
              Native HTML cepat &amp; menyorot segmen aktif; LibreOffice PDF menampilkan tata letak, halaman, dan titik Daftar Isi 1:1 persis LibreOffice Writer.
            </span>
          </div>

          <div className="row">
            <button onClick={handleSaveGeneral} className="btn btn-primary">Save Settings</button>
            {generalSaved && <span className="text-success">✓ Saved</span>}
          </div>
        </div>
      )}
    </div>
  )
}
