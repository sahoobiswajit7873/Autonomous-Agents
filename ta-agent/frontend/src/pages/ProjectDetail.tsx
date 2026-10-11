import { useParams, Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import Nav from '../components/Nav'
import JobStatus from '../components/JobStatus'

const STAGES = [
  'ingest_documents',
  'extract_requirements',
  'clarify',
  'explore_app',
  'design_tests',
  'review_tests',
  'generate_scripts',
  'verify_scripts',
  'execute_run',
  'triage',
  'report',
]

const STAGE_LABELS: Record<string, string> = {
  ingest_documents: 'Ingest',
  extract_requirements: 'Extract Reqs',
  clarify: 'Clarify',
  explore_app: 'Explore',
  design_tests: 'Design',
  review_tests: 'Review',
  generate_scripts: 'Generate',
  verify_scripts: 'Verify',
  execute_run: 'Execute',
  triage: 'Triage',
  report: 'Report',
}

function stageClass(currentStage: string | null, failed: boolean, stage: string) {
  const currentIdx = STAGES.indexOf(currentStage ?? '')
  const thisIdx = STAGES.indexOf(stage)
  if (failed && thisIdx === currentIdx) return 'timeline-step failed'
  if (thisIdx < currentIdx) return 'timeline-step done'
  if (thisIdx === currentIdx) return 'timeline-step active'
  return 'timeline-step'
}

export default function ProjectDetail() {
  const { id } = useParams<{ id: string }>()
  const projectId = Number(id)
  const queryClient = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: () => api.me() })

  const { data: project, isLoading, error } = useQuery({
    queryKey: ['project', projectId],
    queryFn: () => api.getProject(projectId),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      const active = ['INGESTING', 'EXPLORING', 'DESIGNING', 'GENERATING', 'VERIFYING', 'RUNNING']
      return status && active.includes(status) ? 3000 : false
    },
  })

  const handleRerun = async () => {
    await api.triggerRerun(projectId)
    queryClient.invalidateQueries({ queryKey: ['project', projectId] })
  }

  if (isLoading) return (
    <>
      <Nav email={user?.email} />
      <div className="page-container"><div className="loading"><span className="spinner" />Loading project…</div></div>
    </>
  )

  if (error || !project) return (
    <>
      <Nav email={user?.email} />
      <div className="page-container"><div className="alert alert-error">Project not found.</div></div>
    </>
  )

  const isFailed = project.status === 'FAILED'

  return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="page-header">
          <div>
            <h1>{project.name}</h1>
            <p style={{ margin: 0, fontSize: 13, color: '#6b7280' }}>{project.base_url}</p>
          </div>
          <span className="spacer" />
          {project.status === 'COMPLETED' && (
            <button className="btn btn-secondary" onClick={handleRerun}>Re-run tests</button>
          )}
        </div>

        {/* Stage timeline */}
        <div className="timeline" role="list" aria-label="Workflow stages">
          {STAGES.map((s) => (
            <div
              key={s}
              className={stageClass(project.stage, isFailed, s)}
              role="listitem"
              title={STAGE_LABELS[s]}
            >
              {STAGE_LABELS[s]}
            </div>
          ))}
        </div>

        {/* Job status / live updates */}
        <JobStatus projectId={projectId} />

        {/* Pending actions */}
        {project.pending_action === 'CLARIFY' && (
          <div className="alert alert-warning">
            The system has clarification questions for you.{' '}
            <Link to={`/projects/${projectId}/clarifications`}>Answer them →</Link>
          </div>
        )}
        {project.pending_action === 'REVIEW_TESTS' && (
          <div className="alert alert-warning">
            Test cases are ready for review.{' '}
            <Link to={`/projects/${projectId}/test-cases`}>Review them →</Link>
          </div>
        )}

        {/* Documents */}
        <div className="card">
          <h2 style={{ margin: '0 0 14px', fontSize: 16 }}>Documents</h2>
          <table>
            <thead>
              <tr><th>Filename</th><th>Type</th><th>Status</th><th>Error</th></tr>
            </thead>
            <tbody>
              {project.documents.map((doc) => (
                <tr key={doc.id}>
                  <td>{doc.filename}</td>
                  <td><span className="badge badge-draft">{doc.doc_type}</span></td>
                  <td>
                    <span className={`badge ${doc.status === 'PARSED' ? 'badge-passed' : doc.status === 'FAILED' ? 'badge-failed' : 'badge-skipped'}`}>
                      {doc.status}
                    </span>
                  </td>
                  <td style={{ fontSize: 12, color: '#dc2626' }}>{doc.error ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Quick links */}
        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
          <Link to={`/projects/${projectId}/clarifications`} className="btn btn-secondary">
            Clarifications
          </Link>
          <Link to={`/projects/${projectId}/test-cases`} className="btn btn-secondary">
            Test Cases
          </Link>
          {project.status === 'COMPLETED' && (
            <Link to={`/projects/${projectId}/runs`} className="btn btn-secondary">
              Run Results
            </Link>
          )}
        </div>
      </div>
    </>
  )
}
