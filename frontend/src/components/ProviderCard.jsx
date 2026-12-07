import { useState, useEffect, useCallback } from 'react'
import { fetchModels, fetchProviderHealth, setProviderModel, testProvider } from '../api'
import ModelPicker from './ModelPicker.jsx'

function formatRelativeTime(iso) {
  if (!iso) return ''
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`
  return `${Math.round(diff / 86400)}d ago`
}

const dotStyle = (state) => ({
  display: 'inline-block',
  width: 8,
  height: 8,
  borderRadius: '50%',
  marginRight: 6,
  background: state === 'online' ? '#4caf50' : state === 'offline' ? '#f44336' : '#bbb',
  boxShadow: state === 'online' ? '0 0 4px #4caf50' : 'none',
})

export default function ProviderCard({ provider, isDefault, onSetDefault, onEdit, onDelete, onModelChanged }) {
  const [health, setHealth] = useState('checking') // 'checking' | 'online' | 'offline'
  const [latency, setLatency] = useState(null)
  const [models, setModels] = useState([])
  const [loadingModels, setLoadingModels] = useState(false)
  const [modelsError, setModelsError] = useState('')
  const [setDefaultError, setSetDefaultError] = useState('')
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState(provider.test_results?.[provider.model] || null)

  useEffect(() => {
    setTestResult(provider.test_results?.[provider.model] || null)
  }, [provider.test_results, provider.model])

  const checkHealth = useCallback(async () => {
    setHealth('checking')
    try {
      const { online, latency_ms } = await fetchProviderHealth(provider.id)
      setHealth(online ? 'online' : 'offline')
      setLatency(latency_ms)
      return online
    } catch {
      setHealth('offline')
      return false
    }
  }, [provider.id])

  const loadModels = useCallback(async () => {
    setLoadingModels(true)
    setModelsError('')
    try {
      const { models: list } = await fetchModels(provider.id)
      setModels(list || [])
    } catch {
      setModelsError('Could not fetch models')
      setModels([])
    } finally {
      setLoadingModels(false)
    }
  }, [provider.id])

  const refresh = useCallback(async () => {
    const online = await checkHealth()
    if (online) await loadModels()
    else setModels([])
  }, [checkHealth, loadModels])

  useEffect(() => { refresh() }, [refresh])

  async function handleModelSelect(model) {
    await setProviderModel(provider.id, model)
    setTestResult(provider.test_results?.[model] || null)
    onModelChanged?.()
  }

  async function handleTest() {
    if (!provider.model) return
    setTesting(true)
    try {
      const result = await testProvider(provider.id, provider.model)
      setTestResult(result)
      if (result.ok) setHealth('online')
      onModelChanged?.()
    } catch (e) {
      setTestResult({ ok: false, error: e.message, tested_at: new Date().toISOString() })
    } finally {
      setTesting(false)
      checkHealth()
    }
  }

  async function handleSetDefault() {
    setSetDefaultError('')
    try {
      await onSetDefault()
    } catch (err) {
      setSetDefaultError(err?.message || 'Failed')
    }
  }

  const hasModel = !!provider.model

  return (
    <div className={`provider-card${isDefault ? ' active' : ''}`}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem' }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div className="provider-card-header" style={{ flexWrap: 'wrap' }}>
            <strong>{provider.label || provider.type}</strong>
            <span className="badge badge-gray">{provider.type}</span>
            <span style={{ fontSize: 12, color: health === 'online' ? '#2e7d32' : health === 'offline' ? '#c62828' : '#888' }}>
              <span style={dotStyle(health)} />
              {health === 'checking' ? 'Checking…' : health === 'online' ? `Online${latency != null ? ` · ${latency}ms` : ''}` : 'Offline'}
            </span>
            {isDefault && <span className="badge badge-blue">★ Default</span>}
          </div>

          {provider.base_url && (
            <div className="text-muted" style={{ fontSize: '.8rem', marginTop: '.2rem' }}>{provider.base_url}</div>
          )}

          <div style={{ marginTop: '.75rem' }}>
            <div style={{ fontSize: 12, color: '#555', marginBottom: 4 }}>
              Active model: {hasModel ? <strong>{provider.model}</strong> : <em style={{ color: '#c62828' }}>not set</em>}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
              <ModelPicker
                value={provider.model || ''}
                models={models}
                testResults={provider.test_results || {}}
                disabled={health !== 'online' || loadingModels}
                placeholder={loadingModels ? 'Loading…' : health !== 'online' ? '— provider offline —' : models.length === 0 ? '— no models —' : '— select or search model —'}
                onChange={handleModelSelect}
              />
              <button
                type="button"
                onClick={refresh}
                disabled={loadingModels || health === 'checking'}
                title="Refresh health & models"
                className="btn btn-ghost"
                style={{ padding: '.3rem .55rem', fontSize: 13 }}
              >
                ↻
              </button>
              <button
                type="button"
                onClick={handleTest}
                disabled={testing || !hasModel || health !== 'online'}
                title={!hasModel ? 'Select a model first' : health !== 'online' ? 'Provider offline' : 'Send a ping to verify the model responds'}
                className="btn btn-ghost"
                style={{
                  padding: '.3rem .7rem',
                  fontSize: 12,
                  fontWeight: 600,
                  borderColor: 'var(--blue, #1976d2)',
                  color: 'var(--blue, #1976d2)',
                }}
              >
                {testing ? 'Testing…' : 'Test'}
              </button>
            </div>
            {modelsError && <div style={{ fontSize: 11, color: '#c62828', marginTop: 4 }}>{modelsError}</div>}
            {!hasModel && health === 'online' && models.length > 0 && (
              <div style={{ fontSize: 11, color: '#b26a00', marginTop: 4 }}>⚠ Select a model to activate this provider.</div>
            )}
            {testResult && (
              <div style={{ fontSize: 11, marginTop: 6, color: testResult.ok ? '#2e7d32' : '#c62828' }}>
                {testResult.ok ? (
                  <>
                    ✓ Test OK · {(testResult.latency_ms / 1000).toFixed(2)}s
                    {testResult.chars_per_sec ? ` · ~${testResult.chars_per_sec} char/s` : ''}
                    <span style={{ color: '#888', marginLeft: 6 }}>({formatRelativeTime(testResult.tested_at)})</span>
                  </>
                ) : (
                  <>
                    ✗ Test failed: {testResult.error}
                    <span style={{ color: '#888', marginLeft: 6 }}>({formatRelativeTime(testResult.tested_at)})</span>
                  </>
                )}
              </div>
            )}
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem', alignItems: 'stretch', minWidth: 130 }}>
          <button
            type="button"
            onClick={handleSetDefault}
            disabled={isDefault || !hasModel}
            title={!hasModel ? 'Select a model first' : isDefault ? 'Already default' : 'Use this provider by default'}
            className={isDefault ? 'btn btn-success' : 'btn btn-ghost'}
            style={!isDefault && hasModel ? { color: '#2e7d32', borderColor: '#4caf50' } : undefined}
          >
            {isDefault ? '★ Default' : 'Set as Default'}
          </button>
          {onEdit && (
            <button type="button" onClick={onEdit} className="btn btn-ghost">
              Edit
            </button>
          )}
          <button type="button" onClick={onDelete} className="btn btn-danger">
            Delete
          </button>
        </div>
      </div>
      {setDefaultError && <div style={{ fontSize: 11, color: '#c62828', marginTop: 6 }}>{setDefaultError}</div>}
    </div>
  )
}
