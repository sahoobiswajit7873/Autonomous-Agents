import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import Nav from '../components/Nav'
import type { ProjectSummary } from '../api/types'

const STATUS_LABELS: Record<string, string> = {
  CREATED: 'Created',
  INGESTING: 'Ingesting…',
  AWAITING_CLARIFICATION: 'Needs Clarification',
  EXPLORING: 'Exploring…',
  DESIGNING: 'Designing Tests…',
  AWAITING_TEST_REVIEW: 'Needs Review',
  GENERATING: 'Generating Scripts…',
  VERIFYING: 'Verifying…',
  RUNNING: 'Running…',
  COMPLETED: 'Completed',
  FAILED: 'Failed',
}

function statusClass(status: string) {
  if (status === 'COMPLETED') return 'badge badge-passed'
  if (status === 'FAILED') return 'badge badge-failed'
  if (status.startsWith('AWAITING')) return 'badge badge-draft'
  return 'badge badge-skipped'
}

export default function Projects() {
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: () => api.me() })
  const { data: projects, isLoading, error } = useQuery({
    queryKey: ['projects'],
    queryFn: () => api.listProjects(),
  })

  return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="page-header">
          <h1>Projects</h1>
          <span className="spacer" />
          <Link to="/projects/new" className="btn btn-primary">+ New Project</Link>
        </div>

        {isLoading && (
          <div className="loading">
            <span className="spinner" />
            Loading projects…
          </div>
        )}
        {error && <div className="alert alert-error">Failed to load projects.</div>}

        {projects && projects.length === 0 && (
          <div className="card" style={{ textAlign: 'center', color: '#6b7280' }}>
            No projects yet. <Link to="/projects/new">Create your first project</Link>.
          </div>
        )}

        {projects && projects.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Base URL</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {projects.map((p: ProjectSummary) => (
                  <tr key={p.id}>
                    <td><strong>{p.name}</strong></td>
                    <td style={{ fontSize: 13, color: '#6b7280' }}>{p.base_url}</td>
                    <td><span className={statusClass(p.status)}>{STATUS_LABELS[p.status] ?? p.status}</span></td>
                    <td style={{ fontSize: 12, color: '#9ca3af' }}>{new Date(p.created_at).toLocaleDateString()}</td>
                    <td><Link to={`/projects/${p.id}`} className="btn btn-sm btn-secondary">View</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}
