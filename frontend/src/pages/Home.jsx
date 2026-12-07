import { useState, useMemo, useRef, useEffect } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { fetchFiles, deleteFile, uploadFile, downloadUrl, bulkDownload, fetchSettings, fetchProviders } from '../api'

function LiveDropdown({ filename, navigate, ready }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    function handleClickOutside(e) {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false)
    }
    if (open) document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [open])

  return (
    <div className="dropdown" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="btn btn-success"
        style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}
        title="Pilih mode Live Translate atau Live Review"
      >
        Live <span style={{ fontSize: '.65rem' }}>▼</span>
      </button>
      {open && (
        <div className="dropdown-menu">
          <button
            type="button"
            className="dropdown-item"
            disabled={!ready}
            title={!ready ? 'Konfigurasikan active provider & model di Settings terlebih dahulu' : undefined}
            style={!ready ? { opacity: 0.45, cursor: 'not-allowed' } : undefined}
            onClick={() => {
              if (!ready) return
              setOpen(false)
              navigate(`/live/${encodeURIComponent(filename)}`)
            }}
          >
            ⚡ Live translate
          </button>
          <button
            type="button"
            className="dropdown-item"
            onClick={() => {
              setOpen(false)
              navigate(`/live/${encodeURIComponent(filename)}?review=true`)
            }}
          >
            🔍 Live review
          </button>
        </div>
      )}
    </div>
  )
}

function DownloadDropdown({ filename }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    function handleClickOutside(e) {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false)
    }
    if (open) document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [open])

  return (
    <div className="dropdown" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="btn btn-slate"
        style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}
        title="Download dokumen hasil terjemahan"
      >
        Download <span style={{ fontSize: '.65rem' }}>▼</span>
      </button>
      {open && (
        <div className="dropdown-menu">
          <a
            href={downloadUrl(filename, 'odt')}
            className="dropdown-item"
            onClick={() => setOpen(false)}
          >
            📄 ODT (.odt)
          </a>
          <a
            href={downloadUrl(filename, 'pdf')}
            className="dropdown-item"
            onClick={() => setOpen(false)}
          >
            📑 PDF (.pdf)
          </a>
        </div>
      )}
    </div>
  )
}

export default function Home() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: files = [], isLoading } = useQuery({ queryKey: ['files'], queryFn: fetchFiles })
  const { data: settings, isSuccess: settingsSuccess } = useQuery({ queryKey: ['settings'], queryFn: fetchSettings })
  const { data: providers = [], isSuccess: providersSuccess } = useQuery({ queryKey: ['providers'], queryFn: fetchProviders })
  const activeProvider = providers.find((p) => p.id === settings?.active_provider)
  const providerCheckDone = settingsSuccess && providersSuccess
  const ready = !!activeProvider && !!activeProvider.model
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(null)
  const [isDragging, setIsDragging] = useState(false)
  const [sortOrder, setSortOrder] = useState('asc') // 'asc' | 'desc'
  const [bulkMode, setBulkMode] = useState(false)
  const [marathonMode, setMarathonMode] = useState(false)
  const [marathonParallel, setMarathonParallel] = useState(4)
  const [selectedFiles, setSelectedFiles] = useState([])
  const [bulkFormat, setBulkFormat] = useState('both') // 'odt' | 'pdf' | 'both'
  const [downloadingZip, setDownloadingZip] = useState(false)

  const del = useMutation({
    mutationFn: deleteFile,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['files'] }),
  })

  const sortedFiles = useMemo(() => {
    return [...files].sort((a, b) => {
      const nameA = typeof a === 'string' ? a : a.filename
      const nameB = typeof b === 'string' ? b : b.filename
      const cmp = nameA.localeCompare(nameB, undefined, { numeric: true, sensitivity: 'base' })
      return sortOrder === 'asc' ? cmp : -cmp
    })
  }, [files, sortOrder])

  const allFilenames = useMemo(() => {
    return sortedFiles.map((f) => (typeof f === 'string' ? f : f.filename))
  }, [sortedFiles])

  const allSelected = allFilenames.length > 0 && selectedFiles.length === allFilenames.length

  function toggleSelectAll() {
    if (allSelected) {
      setSelectedFiles([])
    } else {
      setSelectedFiles([...allFilenames])
    }
  }

  function toggleFileSelect(fn) {
    setSelectedFiles((prev) =>
      prev.includes(fn) ? prev.filter((x) => x !== fn) : [...prev, fn]
    )
  }

  async function handleBulkDownload() {
    if (selectedFiles.length === 0) return
    setDownloadingZip(true)
    try {
      await bulkDownload(selectedFiles, bulkFormat)
    } catch (err) {
      alert(`Download gagal: ${err.message}`)
    } finally {
      setDownloadingZip(false)
    }
  }

  function startMarathonRun() {
    if (selectedFiles.length === 0) return
    sessionStorage.setItem('odt_marathon_active', 'true')
    sessionStorage.setItem('odt_marathon_files', JSON.stringify(selectedFiles))
    sessionStorage.setItem('odt_marathon_index', '0')
    sessionStorage.setItem('odt_marathon_parallel', String(marathonParallel))
    navigate(`/complete/${encodeURIComponent(selectedFiles[0])}?marathon=1`)
  }

  async function handleFiles(fileList) {
    if (!fileList || fileList.length === 0) return
    const odtFiles = Array.from(fileList).filter((f) => f.name.toLowerCase().endsWith('.odt'))
    if (odtFiles.length === 0) {
      alert('Only .odt files are accepted.')
      return
    }

    setUploading(true)
    for (let i = 0; i < odtFiles.length; i++) {
      setUploadProgress(`Uploading ${i + 1} of ${odtFiles.length}: ${odtFiles[i].name}`)
      try {
        await uploadFile(odtFiles[i])
      } catch (err) {
        console.error('Upload failed for', odtFiles[i].name, err)
      }
    }

    await qc.invalidateQueries({ queryKey: ['files'] })
    setUploading(false)
    setUploadProgress(null)
  }

  function handleFileInput(e) {
    handleFiles(e.target.files)
    e.target.value = ''
  }

  function handleDragOver(e) {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(true)
  }

  function handleDragLeave(e) {
    e.preventDefault()
    e.stopPropagation()
    if (e.currentTarget.contains(e.relatedTarget)) return
    setIsDragging(false)
  }

  function handleDrop(e) {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
    if (e.dataTransfer && e.dataTransfer.files) {
      handleFiles(e.dataTransfer.files)
    }
  }

  return (
    <div className="page">
      <h1 style={{ marginBottom: '.25rem' }}>ODT Translator</h1>
      <p className="text-muted" style={{ marginBottom: '1.5rem' }}>Upload an ODT file and choose a translation mode.</p>

      {providerCheckDone && !ready && (
        <div style={{
          padding: '.75rem 1rem',
          background: '#fffbeb',
          border: '1px solid #fde68a',
          borderRadius: 'var(--radius)',
          marginBottom: '1.25rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '1rem',
          flexWrap: 'wrap',
        }}>
          <span style={{ fontSize: '.875rem', color: '#92400e' }}>
            <strong>⚠ No active provider.</strong> Set up a provider with a model in Settings to enable AI translation.
          </span>
          <Link to="/settings" className="btn btn-primary" style={{ padding: '.35rem .85rem', fontSize: '.82rem', textDecoration: 'none' }}>
            Open Settings
          </Link>
        </div>
      )}

      <label
        className={`dropzone ${isDragging ? 'dragging' : ''}`}
        onDragOver={handleDragOver}
        onDragEnter={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        style={{ marginBottom: '1.5rem', display: 'block' }}
      >
        <span className="dropzone-icon">📄</span>
        <span style={{ color: 'var(--blue)', fontWeight: 600 }}>
          {isDragging ? 'Drop .odt files here' : 'Click or drag & drop .odt files here'}
        </span>
        <span className="text-muted" style={{ display: 'block', fontSize: '.8rem', marginTop: '.25rem' }}>
          Supports multiple .odt files
        </span>
        <input
          type="file"
          accept=".odt"
          multiple
          onChange={handleFileInput}
          style={{ display: 'none' }}
        />
        {uploading && (
          <span className="text-muted" style={{ display: 'block', marginTop: '.5rem', fontWeight: 500 }}>
            {uploadProgress || 'Uploading...'}
          </span>
        )}
      </label>

      {isLoading && <p className="text-muted">Loading files...</p>}

      {sortedFiles.length > 0 && (
        <div className="stack">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', flexWrap: 'wrap' }}>
              <h2 style={{ margin: 0 }}>Files ({sortedFiles.length})</h2>
              <button
                type="button"
                onClick={() => {
                  setBulkMode((v) => {
                    const next = !v
                    if (next) {
                      setMarathonMode(false)
                      setSelectedFiles([...allFilenames])
                    }
                    return next
                  })
                }}
                className={`btn ${bulkMode ? 'btn-primary' : 'btn-ghost'}`}
                style={{ padding: '.25rem .6rem', fontSize: '.8rem', display: 'flex', alignItems: 'center', gap: '.3rem' }}
                title="Aktifkan mode pemilihan banyak file untuk download bulk ZIP"
              >
                <span>📦 Bulk Download</span>
              </button>

              <button
                type="button"
                disabled={!ready}
                onClick={() => {
                  setMarathonMode((v) => {
                    const next = !v
                    if (next) {
                      setBulkMode(false)
                      const pending = sortedFiles
                        .filter((f) => (f.percent || 0) < 100)
                        .map((f) => (typeof f === 'string' ? f : f.filename))
                      setSelectedFiles(pending.length > 0 ? pending : [...allFilenames])
                    }
                    return next
                  })
                }}
                className={`btn ${marathonMode ? 'btn-primary' : 'btn-ghost'}`}
                style={{ padding: '.25rem .6rem', fontSize: '.8rem', display: 'flex', alignItems: 'center', gap: '.3rem' }}
                title={!ready ? 'Konfigurasikan active provider & model di Settings terlebih dahulu' : 'Translasi otomatis beberapa dokumen berurutan dalam mode Complete'}
              >
                <span>🏃 Marathon</span>
              </button>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
              <span className="text-muted" style={{ fontSize: '.8rem' }}>Sort by name:</span>
              <button
                type="button"
                onClick={() => setSortOrder((prev) => (prev === 'asc' ? 'desc' : 'asc'))}
                className="btn btn-ghost"
                style={{ padding: '.25rem .6rem', fontSize: '.8rem', display: 'flex', alignItems: 'center', gap: '.35rem' }}
                title="Toggle sort direction"
              >
                <span>{sortOrder === 'asc' ? 'A → Z' : 'Z → A'}</span>
                <span style={{ fontSize: '.75rem' }}>{sortOrder === 'asc' ? '▲' : '▼'}</span>
              </button>
            </div>
          </div>

          {marathonMode && (
            <div className="marathon-action-bar">
              <div className="marathon-selection-controls">
                <label
                  style={{
                    display: 'inline-flex',
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: '.45rem',
                    cursor: 'pointer',
                    userSelect: 'none',
                    fontWeight: 600,
                    fontSize: '.85rem',
                    margin: 0,
                  }}
                >
                  <input
                    type="checkbox"
                    checked={allSelected}
                    onChange={toggleSelectAll}
                    style={{ width: '16px', height: '16px', margin: 0, cursor: 'pointer' }}
                  />
                  <span>
                    {allSelected ? 'Batalkan Pilihan Semua' : 'Pilih Semua'} ({selectedFiles.length}/{sortedFiles.length} terpilih)
                  </span>
                </label>
                {selectedFiles.length > 0 && !allSelected && (
                  <button
                    type="button"
                    onClick={() => setSelectedFiles([])}
                    className="btn btn-ghost"
                    style={{ padding: '.15rem .45rem', fontSize: '.75rem', color: '#64748b' }}
                  >
                    Kosongkan
                  </button>
                )}
              </div>

              <div className="marathon-settings-controls">
                <label style={{ display: 'inline-flex', flexDirection: 'row', alignItems: 'center', gap: '.4rem', fontSize: '.82rem', fontWeight: 600, margin: 0 }} title="Jumlah request translasi paralel per dokumen">
                  Paralel:
                  <input
                    type="number"
                    min="1"
                    max="16"
                    value={marathonParallel}
                    onChange={(e) => setMarathonParallel(Math.max(1, Math.min(16, parseInt(e.target.value) || 1)))}
                    className="lang-input"
                    style={{ width: '48px', textAlign: 'center', padding: '.2rem .3rem' }}
                  />
                </label>

                <button
                  type="button"
                  onClick={startMarathonRun}
                  disabled={!ready || selectedFiles.length === 0}
                  className="btn btn-success"
                  style={{ padding: '.3rem .85rem', fontSize: '.85rem', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}
                >
                  ▶ Mulai Marathon ({selectedFiles.length})
                </button>

                <button
                  type="button"
                  onClick={() => { setMarathonMode(false); setSelectedFiles([]) }}
                  className="btn btn-ghost"
                  style={{ padding: '.3rem .55rem', fontSize: '.85rem' }}
                  title="Batal"
                >
                  ✕ Batal
                </button>
              </div>
            </div>
          )}

          {bulkMode && (
            <div className="bulk-action-bar">
              <div className="bulk-selection-controls">
                <label
                  style={{
                    display: 'inline-flex',
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: '.45rem',
                    cursor: 'pointer',
                    userSelect: 'none',
                    fontWeight: 600,
                    fontSize: '.85rem',
                    margin: 0,
                  }}
                >
                  <input
                    type="checkbox"
                    checked={allSelected}
                    onChange={toggleSelectAll}
                    style={{ width: '16px', height: '16px', margin: 0, cursor: 'pointer' }}
                  />
                  <span>
                    {allSelected ? 'Batalkan Pilihan Semua' : 'Pilih Semua'} ({selectedFiles.length}/{sortedFiles.length} terpilih)
                  </span>
                </label>
                {selectedFiles.length > 0 && !allSelected && (
                  <button
                    type="button"
                    onClick={() => setSelectedFiles([])}
                    className="btn btn-ghost"
                    style={{ padding: '.15rem .45rem', fontSize: '.75rem', color: '#64748b' }}
                  >
                    Kosongkan
                  </button>
                )}
              </div>

              <div className="bulk-format-controls">
                <span style={{ fontSize: '.8rem', fontWeight: 600, color: 'var(--text-muted)' }}>Format:</span>
                <div className="bulk-format-pills">
                  <button
                    type="button"
                    className={`format-pill ${bulkFormat === 'odt' ? 'active' : ''}`}
                    onClick={() => setBulkFormat('odt')}
                  >
                    ODT
                  </button>
                  <button
                    type="button"
                    className={`format-pill ${bulkFormat === 'pdf' ? 'active' : ''}`}
                    onClick={() => setBulkFormat('pdf')}
                  >
                    PDF
                  </button>
                  <button
                    type="button"
                    className={`format-pill ${bulkFormat === 'both' ? 'active' : ''}`}
                    onClick={() => setBulkFormat('both')}
                  >
                    Keduanya (ODT + PDF)
                  </button>
                </div>

                <button
                  type="button"
                  onClick={handleBulkDownload}
                  disabled={selectedFiles.length === 0 || downloadingZip}
                  className="btn btn-success"
                  style={{ padding: '.3rem .85rem', fontSize: '.85rem', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}
                >
                  {downloadingZip ? 'Menyiapkan ZIP...' : `⬇ Download ZIP (${selectedFiles.length})`}
                </button>

                <button
                  type="button"
                  onClick={() => { setBulkMode(false); setSelectedFiles([]) }}
                  className="btn btn-ghost"
                  style={{ padding: '.3rem .55rem', fontSize: '.85rem' }}
                  title="Tutup Bulk Download"
                >
                  ✕ Batal
                </button>
              </div>
            </div>
          )}

          {sortedFiles.map((item) => {
            const filename = typeof item === 'string' ? item : item.filename
            const total = item.total || 0
            const translated = item.translated || 0
            const remaining = item.remaining != null ? item.remaining : Math.max(0, total - translated)
            const percent = item.percent != null ? item.percent : (total > 0 ? Math.round((translated / total) * 100) : 0)
            const isSelected = selectedFiles.includes(filename)
            const inSelectionMode = bulkMode || marathonMode

            return (
              <div
                key={filename}
                className={`file-row ${inSelectionMode && isSelected ? 'file-row-selected' : ''}`}
              >
                {inSelectionMode && (
                  <div
                    style={{ display: 'flex', alignItems: 'center', paddingRight: '.35rem' }}
                    onClick={(e) => e.stopPropagation()}
                  >
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={(e) => {
                        e.stopPropagation()
                        toggleFileSelect(filename)
                      }}
                      style={{ width: '18px', height: '18px', cursor: 'pointer', margin: 0 }}
                    />
                  </div>
                )}
                <div
                  className="file-row-info"
                  onClick={inSelectionMode ? () => toggleFileSelect(filename) : undefined}
                  style={inSelectionMode ? { cursor: 'pointer' } : undefined}
                >
                  <span className="file-row-name">{filename}</span>
                  <div className="file-progress-bar-wrap">
                    <div className="file-progress-bar">
                      <div
                        className="file-progress-bar-inner"
                        style={{
                          width: `${percent}%`,
                          background: percent === 100 ? '#10b981' : 'var(--blue, #2563eb)',
                        }}
                      />
                    </div>
                    <span className="file-progress-text">
                      {total > 0 ? (
                        percent === 100 ? (
                          <span style={{ color: '#10b981', fontWeight: 600 }}>Selesai ({total}/{total})</span>
                        ) : translated > 0 ? (
                          <span><b>{translated}</b> / {total} diterjemahkan ({percent}%) • <span style={{ color: '#94a3b8' }}>{remaining} belum</span></span>
                        ) : (
                          <span>Belum diterjemahkan (0 / {total})</span>
                        )
                      ) : (
                        <span>0 segmen</span>
                      )}
                    </span>
                  </div>
                </div>
                <div className="file-row-actions">
                  <LiveDropdown filename={filename} navigate={navigate} ready={ready} />
                  <button
                    onClick={() => navigate(`/complete/${encodeURIComponent(filename)}`)}
                    disabled={!ready}
                    title={!ready ? 'Konfigurasikan active provider & model di Settings terlebih dahulu' : undefined}
                    className="btn btn-primary"
                  >
                    Complete
                  </button>
                  <DownloadDropdown filename={filename} />
                  <button onClick={() => del.mutate(filename)} className="btn btn-danger">Delete</button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {!isLoading && sortedFiles.length === 0 && (
        <p className="text-muted" style={{ textAlign: 'center', marginTop: '2rem' }}>No files uploaded yet.</p>
      )}
    </div>
  )
}
