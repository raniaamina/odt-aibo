const BASE = '/api'

export async function fetchFiles() {
  const r = await fetch(`${BASE}/files/`)
  return r.json()
}

export async function uploadFile(file) {
  const fd = new FormData()
  fd.append('file', file)
  const r = await fetch(`${BASE}/files/upload`, { method: 'POST', body: fd })
  return r.json()
}

export async function uploadFiles(files) {
  const fd = new FormData()
  for (const file of files) {
    fd.append('files', file)
  }
  const r = await fetch(`${BASE}/files/upload`, { method: 'POST', body: fd })
  return r.json()
}

export async function deleteFile(filename) {
  return fetch(`${BASE}/files/${filename}`, { method: 'DELETE' })
}

export function downloadUrl(filename, format = 'odt') {
  return `${BASE}/files/${encodeURIComponent(filename)}/download?format=${format}`
}

export function previewPdfUrl(filename, kind = 'translated', version = 0, activeSegId = '', engine = '') {
  const activeParam = activeSegId ? `&active=${encodeURIComponent(activeSegId)}` : ''
  const engineParam = engine ? `&engine=${encodeURIComponent(engine)}` : ''
  return `${BASE}/files/${encodeURIComponent(filename)}/preview?kind=${kind}&v=${version}${activeParam}${engineParam}`
}

export async function bulkDownload(filenames, format = 'odt') {
  const r = await fetch(`${BASE}/files/bulk-download`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filenames, format }),
  })
  if (!r.ok) {
    const err = await r.json().catch(() => ({}))
    throw new Error(err.detail || 'Failed to create ZIP archive')
  }
  const blob = await r.blob()
  const url = window.URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `translations-${format}.zip`
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.URL.revokeObjectURL(url)
}

export async function fetchSettings() {
  const r = await fetch(`${BASE}/settings`)
  return r.json()
}

export async function saveSettings(data) {
  const r = await fetch(`${BASE}/settings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  return r.json()
}

export async function fetchProviders() {
  const r = await fetch(`${BASE}/providers/`)
  return r.json()
}

export async function saveProvider(data) {
  const r = await fetch(`${BASE}/providers/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    throw new Error(body.detail || `Failed (${r.status})`)
  }
  return r.json()
}

export async function deleteProvider(id) {
  return fetch(`${BASE}/providers/${id}`, { method: 'DELETE' })
}

export async function fetchModels(providerId) {
  const r = await fetch(`${BASE}/providers/${providerId}/models`)
  return r.json()
}

export async function fetchProviderHealth(providerId) {
  const r = await fetch(`${BASE}/providers/${providerId}/health`)
  return r.json()
}

export async function testProvider(providerId, model) {
  const r = await fetch(`${BASE}/providers/${providerId}/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model }),
  })
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    throw new Error(body.detail || `Failed (${r.status})`)
  }
  return r.json()
}

export async function setProviderModel(id, model) {
  const r = await fetch(`${BASE}/providers/${id}/model`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model }),
  })
  return r.json()
}

export async function setActiveProvider(id) {
  const r = await fetch(`${BASE}/providers/active/${id}`, { method: 'POST' })
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    throw new Error(body.detail || `Failed (${r.status})`)
  }
  return r.json()
}

export async function fetchGlossary(scope) {
  const r = await fetch(`${BASE}/glossary/${scope}`)
  return r.json()
}

export async function saveGlossary(scope, entries) {
  const r = await fetch(`${BASE}/glossary/${scope}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(entries),
  })
  return r.json()
}

export async function fetchRules(scope) {
  const r = await fetch(`${BASE}/rules/${scope}`)
  return r.json()
}

export async function saveRules(scope, content) {
  const r = await fetch(`${BASE}/rules/${scope}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
  return r.json()
}

export async function startTranslation(filename, opts = {}) {
  const r = await fetch(`${BASE}/translate/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename, ...opts }),
  })
  return r.json()
}

export async function getSession(filename) {
  const r = await fetch(`${BASE}/translate/session/${encodeURIComponent(filename)}`)
  if (!r.ok) return null
  return r.json()
}

export async function resetSession(filename) {
  const r = await fetch(`${BASE}/translate/session/${encodeURIComponent(filename)}`, { method: 'DELETE' })
  return r.json()
}

export async function approveSegment(filename, segment_id, translation, fuzzy = false) {
  const r = await fetch(`${BASE}/translate/approve`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename, segment_id, translation, fuzzy }),
  })
  return r.json()
}

export async function replaceInSession(filename, find, replace, matchCase = false) {
  const r = await fetch(`${BASE}/translate/replace`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename, find, replace, match_case: matchCase }),
  })
  return r.json()
}

export function liveStream(filename, segment_id, source, model = '', langs = {}, signal = undefined) {
  return fetch(`${BASE}/translate/live/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename, segment_id, source, model, ...langs }),
    signal,
  })
}

export function completeStart(filename, batch_size = 10, concurrency = 4, model = '', langs = {}) {
  return fetch(`${BASE}/translate/complete/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename, batch_size, concurrency, model, ...langs }),
  })
}

export async function completePause(filename) {
  return fetch(`${BASE}/translate/complete/pause/${encodeURIComponent(filename)}`, { method: 'POST' })
}

export async function completeResume(filename) {
  return fetch(`${BASE}/translate/complete/resume/${encodeURIComponent(filename)}`, { method: 'POST' })
}

export async function completeStop(filename) {
  return fetch(`${BASE}/translate/complete/stop/${encodeURIComponent(filename)}`, { method: 'POST' })
}

export async function exportTranslated(filename) {
  const r = await fetch(`${BASE}/translate/export`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename }),
  })
  return r.json()
}
