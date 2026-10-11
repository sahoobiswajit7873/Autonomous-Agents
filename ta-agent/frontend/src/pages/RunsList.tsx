import { useParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import Nav from '../components/Nav'
import type { RunSummary } from '../api/types'

const KIND_LABEL: Record<string, string> = {
  VERIFY: 'Verification',
  EXECUTE: 'Execution',
}

function statusBadge(status: string) {
  if (status === 'DONE') return 'badge-passed'
  if (status === 'FAILED') return 'badge-failed'
  if (status === 'RUNNING') return 'badge-draft'
  return 'badge-skipped'
}

export default function RunsList() {
  const { id } = useParams<{ id: string }>()
  const projectId = Number(id)
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: () => api.me() })
  const { data: project } = useQuery({
    queryKey: ['project', projectId],
    queryFn: () => api.getProject(projectId),
  })

  const { data: runs, isLoading, error } = useQuery({
    queryKey: ['runs', projectId],
    queryFn: () => api.listRuns(projectId),
    refetchInterval: (query) => {
      const data: RunSummary[] | undefined = query.state.data
      const hasActive = data?.some((r) => r.status === 'RUNNING')
      return hasActive ? 3000 : false
    },
  })

  return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="page-header">
          <div>
            <h1>Run History</h1>
            {project && (
              <p style={{ margin: 0, fontSize: 13, color: '#6b7280' }}>
                <Link to={`/projects/${projectId}`}>{project.name}</Link>
              </p>
            )}
          </div>
        </div>

        {isLoading && (
          <div className="loading">
            <span className="spinner" />
            Loading runs…
          </div>
        )}

        {error && <div className="alert alert-error">Failed to load runs.</div>}

        {runs && runs.length === 0 && (
          <div className="alert alert-info">No runs yet for this project.</div>
        )}

        {runs && runs.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Kind</th>
                  <th>Status</th>
                  <th>Passed</th>
                  <th>Failed</th>
                  <th>Started</th>
                  <th>Finished</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td style={{ fontSize: 13 }}>{r.id}</td>
                    <td>
                      <span className="badge badge-draft">{KIND_LABEL[r.kind] ?? r.kind}</span>
                    </td>
                    <td>
                      <span className={`badge ${statusBadge(r.status)}`}>{r.status}</span>
                    </td>
                    <td style={{ color: '#16a34a', fontWeight: 600 }}>{r.passed}</td>
                    <td style={{ color: r.failed > 0 ? '#dc2626' : undefined, fontWeight: 600 }}>
                      {r.failed}
                    </td>
                    <td style={{ fontSize: 12, color: '#6b7280' }}>
                      {r.started_at ? new Date(r.started_at).toLocaleString() : '—'}
                    </td>
                    <td style={{ fontSize: 12, color: '#6b7280' }}>
                      {r.finished_at ? new Date(r.finished_at).toLocaleString() : '—'}
                    </td>
                    <td>
                      <Link to={`/runs/${r.id}`} className="btn btn-sm btn-secondary">
                        View
                      </Link>
                    </td>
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
