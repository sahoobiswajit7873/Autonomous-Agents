import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../api/client'
import Nav from '../components/Nav'
import type { TestCaseOut } from '../api/types'

export default function TestCaseReview() {
  const { id } = useParams<{ id: string }>()
  const projectId = Number(id)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: () => api.me() })

  const { data: testCases, isLoading } = useQuery({
    queryKey: ['test-cases', projectId],
    queryFn: () => api.getTestCases(projectId),
  })

  const { data: requirements } = useQuery({
    queryKey: ['requirements', projectId],
    queryFn: () => api.getRequirements(projectId),
  })

  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitSuccess, setSubmitSuccess] = useState(false)

  const patchMutation = useMutation({
    mutationFn: ({ tcId, patch }: { tcId: number; patch: Record<string, unknown> }) =>
      api.updateTestCase(projectId, tcId, patch),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['test-cases', projectId] })
    },
  })

  const submitMutation = useMutation({
    mutationFn: () => api.submitTestReview(projectId),
    onSuccess: () => {
      setSubmitSuccess(true)
      queryClient.invalidateQueries({ queryKey: ['project', projectId] })
      setTimeout(() => navigate(`/projects/${projectId}`), 1500)
    },
    onError: (err) => {
      if (err instanceof ApiError) setSubmitError(err.message)
      else setSubmitError('Submit failed.')
    },
  })

  const setStatus = (tc: TestCaseOut, status: 'APPROVED' | 'REJECTED' | 'DRAFT') => {
    patchMutation.mutate({ tcId: tc.id, patch: { status } })
  }

  if (isLoading) return (
    <>
      <Nav email={user?.email} />
      <div className="page-container"><div className="loading"><span className="spinner" />Loading…</div></div>
    </>
  )

  const reqMap = Object.fromEntries((requirements ?? []).map((r) => [r.req_key, r]))
  const approvedCount = (testCases ?? []).filter((tc) => tc.status === 'APPROVED').length

  // Group by req_key
  const groups: Record<string, TestCaseOut[]> = {}
  for (const tc of testCases ?? []) {
    if (!groups[tc.req_key]) groups[tc.req_key] = []
    groups[tc.req_key].push(tc)
  }

  return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="page-header">
          <h1>Test Case Review</h1>
          <span className="spacer" />
          <span style={{ fontSize: 14, color: '#6b7280' }}>
            {approvedCount} approved of {testCases?.length ?? 0}
          </span>
        </div>

        {submitError && <div className="alert alert-error">{submitError}</div>}
        {submitSuccess && <div className="alert alert-success">Test review submitted — generating scripts…</div>}

        <p style={{ color: '#6b7280', marginTop: 0 }}>
          Review each test case. Approve or reject, then submit to proceed.
        </p>

        {Object.entries(groups).map(([reqKey, tcs]) => {
          const req = reqMap[reqKey]
          return (
            <div key={reqKey} style={{ marginBottom: 28 }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, marginBottom: 10 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>{reqKey}</h2>
                {req && <span style={{ fontSize: 13, color: '#6b7280' }}>{req.title}</span>}
              </div>
              {req && (
                <div className="source-quote" style={{ marginBottom: 12 }}>
                  "{req.source_quote}"
                </div>
              )}

              {tcs.map((tc) => (
                <div key={tc.id} className={`tc-card ${tc.status.toLowerCase()}`}>
                  <div className="tc-card-header">
                    <span className="badge badge-skipped" style={{ fontSize: 11 }}>{tc.tc_key}</span>
                    <h3>{tc.title}</h3>
                    <span className="badge badge-skipped">{tc.type}</span>
                    <span className={`badge ${tc.priority === 'P1' ? 'badge-failed' : tc.priority === 'P2' ? 'badge-draft' : 'badge-skipped'}`}>
                      {tc.priority}
                    </span>
                    <span className="spacer" />
                    <span className={`badge ${tc.status === 'APPROVED' ? 'badge-approved' : tc.status === 'REJECTED' ? 'badge-rejected' : 'badge-draft'}`}>
                      {tc.status}
                    </span>
                  </div>

                  {tc.preconditions.length > 0 && (
                    <div style={{ marginBottom: 8 }}>
                      <strong style={{ fontSize: 12 }}>Preconditions:</strong>
                      <ul style={{ margin: '4px 0 0', paddingLeft: 18, fontSize: 13 }}>
                        {tc.preconditions.map((p, i) => <li key={i}>{p}</li>)}
                      </ul>
                    </div>
                  )}

                  <div style={{ marginBottom: 8 }}>
                    <strong style={{ fontSize: 12 }}>Steps:</strong>
                    <ol style={{ margin: '4px 0 0', paddingLeft: 18, fontSize: 13 }}>
                      {tc.steps.map((s, i) => <li key={i}>{s}</li>)}
                    </ol>
                  </div>

                  <div style={{ marginBottom: 10 }}>
                    <strong style={{ fontSize: 12 }}>Expected results:</strong>
                    {tc.expected.map((ex, i) => (
                      <div key={i} style={{ marginTop: 6 }}>
                        <span className="badge badge-draft" style={{ fontSize: 11, marginRight: 6 }}>{ex.kind}</span>
                        <span style={{ fontSize: 13 }}>{ex.text ?? ex.target_description ?? ex.kind}</span>
                        <div className="source-quote">"{ex.source_quote}"</div>
                      </div>
                    ))}
                  </div>

                  <div style={{ display: 'flex', gap: 8 }}>
                    <button
                      className="btn btn-sm btn-success"
                      onClick={() => setStatus(tc, 'APPROVED')}
                      disabled={tc.status === 'APPROVED' || patchMutation.isPending}
                    >
                      Approve
                    </button>
                    <button
                      className="btn btn-sm btn-danger"
                      onClick={() => setStatus(tc, 'REJECTED')}
                      disabled={tc.status === 'REJECTED' || patchMutation.isPending}
                    >
                      Reject
                    </button>
                    {tc.status !== 'DRAFT' && (
                      <button
                        className="btn btn-sm btn-secondary"
                        onClick={() => setStatus(tc, 'DRAFT')}
                        disabled={patchMutation.isPending}
                      >
                        Reset
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )
        })}

        <div style={{ marginTop: 20, borderTop: '1px solid #e2e8f0', paddingTop: 20 }}>
          <button
            className="btn btn-primary"
            onClick={() => submitMutation.mutate()}
            disabled={approvedCount === 0 || submitMutation.isPending}
          >
            {submitMutation.isPending ? 'Submitting…' : `Submit ${approvedCount} approved test case${approvedCount !== 1 ? 's' : ''}`}
          </button>
          {approvedCount === 0 && (
            <span style={{ marginLeft: 12, fontSize: 13, color: '#6b7280' }}>
              Approve at least one test case to continue.
            </span>
          )}
        </div>
      </div>
    </>
  )
}
