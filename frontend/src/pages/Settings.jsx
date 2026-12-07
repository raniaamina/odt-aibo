import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  fetchProviders, saveProvider, deleteProvider, setActiveProvider,
  fetchSettings, saveSettings,
} from '../api'
import ProviderForm from '../components/ProviderForm.jsx'
import ProviderCard from '../components/ProviderCard.jsx'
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
  const [editingProvider, setEditingProvider] = useState(null)
  const [general, setGeneral] = useState({ source_lang: 'en', target_lang: 'id', tone: 'formal', include_headers_footers: false, include_footnotes: false, include_captions: false, preview_engine: 'html' })
  const [generalSaved, setGeneralSaved] = useState(false)

  const { data: providers = [] } = useQuery({ queryKey: ['providers'], queryFn: fetchProviders })
  const { data: settingsData } = useQuery({ queryKey: ['settings'], queryFn: fetchSettings })

  useEffect(() => {
    if (settingsData) setGeneral(settingsData)
  }, [settingsData])

  const saveMutation = useMutation({
    mutationFn: saveProvider,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['providers'] })
      qc.invalidateQueries({ queryKey: ['settings'] })
      setShowForm(false)
      setEditingProvider(null)
    },
  })
  const deleteMutation = useMutation({
    mutationFn: deleteProvider,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['providers'] })
      qc.invalidateQueries({ queryKey: ['settings'] })
    },
  })

  async function handleSetDefault(providerId) {
    await setActiveProvider(providerId)
    qc.invalidateQueries({ queryKey: ['providers'] })
    qc.invalidateQueries({ queryKey: ['settings'] })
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
          {showForm && !editingProvider && (
            <ProviderForm onSave={p => saveMutation.mutate(p)} onCancel={() => setShowForm(false)} />
          )}
          {editingProvider && (
            <ProviderForm
              initial={editingProvider}
              onSave={p => saveMutation.mutate(p)}
              onCancel={() => setEditingProvider(null)}
            />
          )}
          {!showForm && !editingProvider && (
            <button onClick={() => setShowForm(true)} className="btn btn-primary" style={{ alignSelf: 'flex-start' }}>+ Add Provider</button>
          )}

          {providers.length === 0 && (
            <p className="text-muted">No providers configured. Add one to start translating.</p>
          )}

          {providers.map(p => (
            <ProviderCard
              key={p.id}
              provider={p}
              isDefault={p.id === activeId}
              onSetDefault={() => handleSetDefault(p.id)}
              onEdit={() => setEditingProvider(p)}
              onDelete={() => deleteMutation.mutate(p.id)}
              onModelChanged={() => {
                qc.invalidateQueries({ queryKey: ['providers'] })
                qc.invalidateQueries({ queryKey: ['settings'] })
              }}
            />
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
              <input list="odt-lang-presets" value={general.source_lang || ''} onChange={e => setGeneral(p => ({ ...p, source_lang: e.target.value }))} />
            </label>
            <label>
              <span>Target Language</span>
              <input list="odt-lang-presets" value={general.target_lang || ''} onChange={e => setGeneral(p => ({ ...p, target_lang: e.target.value }))} />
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
                <option value="html">Native HTML / Python (Instant + Segment Highlight)</option>
                <option value="libreoffice">LibreOffice PDF (1:1 Exact Writer Layout)</option>
              </select>
            </label>
            <span className="text-muted" style={{ fontSize: '.76rem' }}>
              Native HTML is instant and highlights active segments; LibreOffice PDF preserves layout, pages, and Table of Contents leaders 1:1 matching LibreOffice Writer.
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
