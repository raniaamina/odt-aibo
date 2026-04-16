import { useState, useEffect } from 'react'
import { fetchSettings, saveSettings, fetchProviders } from '../api'
import ProviderForm from '../components/ProviderForm.jsx'
import GlossaryManager from '../components/GlossaryManager.jsx'
import RulesEditor from '../components/RulesEditor.jsx'

export default function Settings() {
  const [settings, setSettings] = useState(null)
  const [providers, setProviders] = useState([])

  async function reload() {
    setSettings(await fetchSettings())
    setProviders(await fetchProviders())
  }
  useEffect(() => { reload() }, [])

  if (!settings) return <div style={{ padding: '2rem' }}>Loading...</div>

  async function update(patch) {
    const next = { ...settings, ...patch }
    setSettings(next)
    await saveSettings({
      source_lang: next.source_lang,
      target_lang: next.target_lang,
      tone: next.tone,
      include_headers_footers: next.include_headers_footers,
      include_footnotes: next.include_footnotes,
      include_captions: next.include_captions,
    })
  }

  return (
    <div style={{ padding: '2rem', maxWidth: 900, margin: '0 auto', display: 'grid', gap: '2rem' }}>
      <section>
        <h2>Defaults</h2>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem' }}>
          <label>Source Lang: <input value={settings.source_lang} onChange={(e) => update({ source_lang: e.target.value })} /></label>
          <label>Target Lang: <input value={settings.target_lang} onChange={(e) => update({ target_lang: e.target.value })} /></label>
          <label>Tone:
            <select value={settings.tone} onChange={(e) => update({ tone: e.target.value })}>
              <option value="formal">Formal</option>
              <option value="casual">Casual</option>
            </select>
          </label>
        </div>
        <h3 style={{ marginTop: '1rem' }}>Optional Elements</h3>
        <label style={{ display: 'block' }}>
          <input type="checkbox" checked={!!settings.include_headers_footers} onChange={(e) => update({ include_headers_footers: e.target.checked })} />
          Include Headers & Footers
        </label>
        <label style={{ display: 'block' }}>
          <input type="checkbox" checked={!!settings.include_footnotes} onChange={(e) => update({ include_footnotes: e.target.checked })} />
          Include Footnotes
        </label>
        <label style={{ display: 'block' }}>
          <input type="checkbox" checked={!!settings.include_captions} onChange={(e) => update({ include_captions: e.target.checked })} />
          Include Image Captions
        </label>
      </section>

      <ProviderForm providers={providers} activeId={settings.active_provider} onChange={reload} />
      <GlossaryManager scope="global" />
      <RulesEditor scope="global" />
    </div>
  )
}
