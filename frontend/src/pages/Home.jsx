import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { fetchFiles, deleteFile, uploadFile, downloadUrl } from '../api'

export default function Home() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: files = [], isLoading } = useQuery({ queryKey: ['files'], queryFn: fetchFiles })
  const [uploading, setUploading] = useState(false)

  const del = useMutation({
    mutationFn: deleteFile,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['files'] }),
  })

  async function handleUpload(e) {
    const file = e.target.files[0]
    if (!file) return
    setUploading(true)
    await uploadFile(file)
    qc.invalidateQueries({ queryKey: ['files'] })
    setUploading(false)
    e.target.value = ''
  }

  return (
    <div className="page">
      <h1 style={{ marginBottom: '.25rem' }}>ODT Translator</h1>
      <p className="text-muted" style={{ marginBottom: '1.5rem' }}>Upload an ODT file and choose a translation mode.</p>

      <label className="dropzone" style={{ marginBottom: '1.5rem', display: 'block' }}>
        <span className="dropzone-icon">📄</span>
        <span style={{ color: 'var(--blue)', fontWeight: 600 }}>Click to upload an .odt file</span>
        <span className="text-muted" style={{ display: 'block', fontSize: '.8rem', marginTop: '.25rem' }}>.odt files only</span>
        <input type="file" accept=".odt" onChange={handleUpload} style={{ display: 'none' }} />
        {uploading && <span className="text-muted" style={{ display: 'block', marginTop: '.5rem' }}>Uploading...</span>}
      </label>

      {isLoading && <p className="text-muted">Loading files...</p>}

      {files.length > 0 && (
        <div className="stack">
          <h2>Files</h2>
          {files.map((filename) => (
            <div key={filename} className="file-row">
              <span className="file-row-name">{filename}</span>
              <button onClick={() => navigate(`/live/${encodeURIComponent(filename)}`)} className="btn btn-success">Live</button>
              <button onClick={() => navigate(`/complete/${encodeURIComponent(filename)}`)} className="btn btn-primary">Complete</button>
              <a href={downloadUrl(filename, 'odt')} className="btn btn-slate">ODT ↓</a>
              <a href={downloadUrl(filename, 'pdf')} className="btn btn-slate">PDF ↓</a>
              <button onClick={() => del.mutate(filename)} className="btn btn-danger">Delete</button>
            </div>
          ))}
        </div>
      )}

      {!isLoading && files.length === 0 && (
        <p className="text-muted" style={{ textAlign: 'center', marginTop: '2rem' }}>No files uploaded yet.</p>
      )}
    </div>
  )
}
