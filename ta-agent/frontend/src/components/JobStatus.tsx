import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'

const POLLING_STATUSES = new Set(['QUEUED', 'RUNNING'])

const STAGE_LABELS: Record<string, string> = {
  ingest_documents: 'Ingesting',
  extract_requirements: 'Extracting Reqs',
  clarify: 'Awaiting Clarification',
  explore_app: 'Exploring App',
  design_tests: 'Designing Tests',
  review_tests: 'Awaiting Review',
  generate_scripts: 'Generating Scripts',
  verify_scripts: 'Verifying Scripts',
  execute_run: 'Running Tests',
  triage: 'Triaging',
  report: 'Reporting',
}

interface Props {
  projectId: number
}

export default function JobStatus({ projectId }: Props) {
  const { data: job, error } = useQuery({
    queryKey: ['job', projectId],
    queryFn: () => api.getJob(projectId),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status && POLLING_STATUSES.has(status) ? 3000 : false
    },
  })

  if (error) return null
  if (!job) return null

  const isActive = POLLING_STATUSES.has(job.status)
  const stageLabel = job.stage ? (STAGE_LABELS[job.stage] ?? job.stage) : ''

  return (
    <div
      className={`alert ${
        job.status === 'FAILED'
          ? 'alert-error'
          : job.status === 'DONE'
          ? 'alert-success'
          : 'alert-info'
      }`}
      role="status"
      aria-live="polite"
    >
      {isActive && (
        <span
          className="spinner"
          style={{ display: 'inline-block', verticalAlign: 'middle', marginRight: 8 }}
        />
      )}
      <strong>
        {job.status === 'FAILED' && 'Job failed'}
        {job.status === 'DONE' && 'Job complete'}
        {job.status === 'AWAITING_INPUT' && 'Waiting for your input'}
        {isActive && `Running: ${stageLabel || job.type}`}
      </strong>
      {job.message && <span style={{ marginLeft: 8, fontSize: 13 }}>{job.message}</span>}
    </div>
  )
}
