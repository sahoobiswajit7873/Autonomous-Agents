import { useState, type FormEvent, type ChangeEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api, ApiError } from '../api/client'
import Nav from '../components/Nav'

const DOC_TYPES = ['BRS', 'SRS', 'HLD', 'LLD', 'OTHER'] as const
type DocType = (typeof DOC_TYPES)[number]

interface FileEntry {
  file: File
  docType: DocType
}

export default function NewProject() {
  const navigate = useNavigate()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: () => api.me() })

  const [name, setName] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [testUsername, setTestUsername] = useState('')
  const [testPassword, setTestPassword] = useState('')
  const [files, setFiles] = useState<FileEntry[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(e.target.files ?? [])
    const entries: FileEntry[] = selected.map((f) => ({ file: f, docType: 'SRS' }))
    setFiles((prev) => [...prev, ...entries])
    e.target.value = ''
  }

  const updateDocType = (index: number, docType: DocType) => {
    setFiles((prev) => prev.map((f, i) => (i === index ? { ...f, docType } : f)))
  }

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index))
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (files.length === 0) {
      setError('Please upload at least one document.')
      return
    }
    setLoading(true)
    const form = new FormData()
    form.append('name', name)
    form.append('base_url', baseUrl)
    if (testUsername) form.append('test_username', testUsername)
    if (testPassword) form.append('test_password', testPassword)
    files.forEach(({ file, docType }) => {
      form.append('files', file)
      form.append('doc_types', docType)
    })
    try {
      const project = await api.createProject(form)
      navigate(`/projects/${project.id}`)
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message)
      } else {
        setError('Failed to create project.')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <Nav email={user?.email} />
      <div className="page-container" style={{ maxWidth: 680 }}>
        <div className="page-header">
          <h1>New Project</h1>
        </div>

        {error && <div className="alert alert-error" role="alert">{error}</div>}

        <form onSubmit={handleSubmit} noValidate>
          <div className="card">
            <h2 style={{ margin: '0 0 16px', fontSize: 16 }}>Project details</h2>
            <div className="form-group">
              <label htmlFor="name">Project name</label>
              <input id="name" type="text" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div className="form-group">
              <label htmlFor="base_url">Application base URL</label>
              <input
                id="base_url" type="url" value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="https://your-app.example.com"
                required
              />
            </div>
          </div>

          <div className="card">
            <h2 style={{ margin: '0 0 6px', fontSize: 16 }}>Test credentials <span style={{ fontWeight: 400, fontSize: 13, color: '#6b7280' }}>(optional)</span></h2>
            <p style={{ marginTop: 0, marginBottom: 14, fontSize: 13, color: '#6b7280' }}>
              Stored encrypted. Used during exploration and test execution.
            </p>
            <div className="form-group">
              <label htmlFor="test_username">Username / Email</label>
              <input id="test_username" type="text" value={testUsername} onChange={(e) => setTestUsername(e.target.value)} autoComplete="off" />
            </div>
            <div className="form-group">
              <label htmlFor="test_password">Password</label>
              <input id="test_password" type="password" value={testPassword} onChange={(e) => setTestPassword(e.target.value)} autoComplete="off" />
            </div>
          </div>

          <div className="card">
            <h2 style={{ margin: '0 0 6px', fontSize: 16 }}>Documents</h2>
            <p style={{ marginTop: 0, marginBottom: 14, fontSize: 13, color: '#6b7280' }}>
              Upload BRS, SRS, HLD, LLD, or OTHER documents (.pdf, .docx, .md, .txt).
            </p>

            <label className="btn btn-secondary" htmlFor="file-input" style={{ cursor: 'pointer', display: 'inline-flex' }}>
              + Add files
              <input id="file-input" type="file" multiple hidden accept=".pdf,.docx,.md,.txt" onChange={handleFileChange} />
            </label>

            {files.length > 0 && (
              <div style={{ marginTop: 12 }}>
                {files.map((entry, i) => (
                  <div className="file-row" key={i}>
                    <span className="file-name">{entry.file.name}</span>
                    <select
                      aria-label={`Document type for ${entry.file.name}`}
                      value={entry.docType}
                      onChange={(e) => updateDocType(i, e.target.value as DocType)}
                      style={{ width: 'auto' }}
                    >
                      {DOC_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
                    </select>
                    <button type="button" className="btn btn-sm btn-danger" onClick={() => removeFile(i)} aria-label={`Remove ${entry.file.name}`}>✕</button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <button className="btn btn-primary" type="submit" disabled={loading}>
            {loading ? 'Creating…' : 'Create project & start analysis'}
          </button>
        </form>
      </div>
    </>
  )
}
