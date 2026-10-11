import { useParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import Nav from '../components/Nav'
import type { ResultOut } from '../api/types'

const classificationBadge: Record<string, string> = {
  FLAKY: 'badge-flaky',
  ENV_ISSUE: 'badge-env',
  TEST_DRIFT: 'badge-drift',
  PRODUCT_BUG_CANDIDATE: 'badge-bug',
  UNKNOWN: 'badge-skipped',
}

const outcomeBadge: Record<string, string> = {
  PASSED: 'badge-passed',
  FAILED: 'badge-failed',
  ERROR: 'badge-error',
  SKIPPED: 'badge-skipped',
}

export default function RunResults() {
  const { runId } = useParams<{ runId: string }>()
  const queryClient = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: () => api.me() })

  // Guard: runId must be a valid numeric string before any query runs.
  const rid = runId !== undefined ? Number(runId) : NaN

  const { data: run, isLoading, error } = useQuery({
    queryKey: ['run', rid],
    queryFn: () => api.getRun(rid),
    enabled: !isNaN(rid),
    refetchInterval: (query) => {
      return query.state.data?.status === 'RUNNING' ? 3000 : false
    },
  })

  const confirmMutation = useMutation({
    mutationFn: ({ resultId, confirmed }: { resultId: number; confirmed: boolean }) =>
      api.confirmResult(rid, resultId, confirmed),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['run', rid] }),
  })

  if (isNaN(rid)) return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="alert alert-error">Invalid run ID.</div>
      </div>
    </>
  )

  if (isLoading) return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="loading"><span className="spinner" />Loading run…</div>
      </div>
    </>
  )

  if (error || !run) return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="alert alert-error">Run not found.</div>
      </div>
    </>
  )

  // results is guaranteed present on RunDetail, but guard defensively.
  const results: ResultOut[] = run.results ?? []

  return (
    <>
      <Nav email={user?.email} />
      <div className="page-container">
        <div className="page-header">
          <h1>Run #{run.id} — {run.kind}</h1>
          <span className="spacer" />
          <span
            className={`badge ${
              run.status === 'DONE'
                ? 'badge-passed'
                : run.status === 'RUNNING'
                ? 'badge-draft'
                : 'badge-failed'
            }`}
          >
            {run.status}
          </span>
        </div>

        {/* Summary */}
        <div className="report-grid" style={{ marginBottom: 20 }}>
          <div className="stat-card">
            <div className="stat-value" style={{ color: '#16a34a' }}>{run.passed}</div>
            <div className="stat-label">Passed</div>
          </div>
          <div className="stat-card">
            <div className="stat-value" style={{ color: '#dc2626' }}>{run.failed}</div>
            <div className="stat-label">Failed</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{results.length}</div>
            <div className="stat-label">Total</div>
          </div>
          {run.started_at && run.finished_at && (
            <div className="stat-card">
              <div className="stat-value" style={{ fontSize: 20 }}>
                {Math.round(
                  (new Date(run.finished_at).getTime() - new Date(run.started_at).getTime()) / 1000,
                )}
                s
              </div>
              <div className="stat-label">Duration</div>
            </div>
          )}
        </div>

        {results.length === 0 && (
          <div className="alert alert-info">No results yet — the run may still be in progress.</div>
        )}

        {/* Results table */}
        {results.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Test Case</th>
                  <th>Outcome</th>
                  <th>Duration</th>
                  <th>Classification</th>
                  <th>Explanation</th>
                  <th>Artifacts</th>
                  <th>Bug?</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <strong style={{ fontSize: 13 }}>{r.tc_key}</strong>
                      <br />
                      <span style={{ fontSize: 12, color: '#6b7280' }}>{r.title}</span>
                    </td>
                    <td>
                      <span className={`badge ${outcomeBadge[r.outcome] ?? 'badge-skipped'}`}>
                        {r.outcome}
                      </span>
                      {r.error && (
                        <details style={{ marginTop: 4 }}>
                          <summary style={{ fontSize: 12, cursor: 'pointer', color: '#dc2626' }}>
                            Error
                          </summary>
                          <pre
                            style={{
                              fontSize: 11,
                              background: '#fef2f2',
                              padding: 6,
                              borderRadius: 4,
                              maxWidth: 300,
                              whiteSpace: 'pre-wrap',
                              wordBreak: 'break-all',
                            }}
                          >
                            {r.error}
                          </pre>
                        </details>
                      )}
                    </td>
                    <td style={{ fontSize: 13 }}>
                      {r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(1)}s` : '—'}
                    </td>
                    <td>
                      {r.classification && (
                        <span
                          className={`badge ${classificationBadge[r.classification] ?? 'badge-skipped'}`}
                        >
                          {r.classification.replace(/_/g, ' ')}
                        </span>
                      )}
                    </td>
                    <td style={{ fontSize: 12, maxWidth: 220, color: '#374151' }}>
                      {r.explanation ?? '—'}
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        {r.has_trace && (
                          <a
                            href={`/api/runs/${rid}/results/${r.id}/artifact/trace`}
                            className="btn btn-sm btn-secondary"
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            Trace
                          </a>
                        )}
                        {r.has_screenshot && (
                          <a
                            href={`/api/runs/${rid}/results/${r.id}/artifact/screenshot`}
                            className="btn btn-sm btn-secondary"
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            Screenshot
                          </a>
                        )}
                        {!r.has_trace && !r.has_screenshot && (
                          <span style={{ color: '#9ca3af', fontSize: 12 }}>—</span>
                        )}
                      </div>
                    </td>
                    <td>
                      {r.classification === 'PRODUCT_BUG_CANDIDATE' && (
                        <label
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: 6,
                            fontSize: 13,
                            cursor: 'pointer',
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={r.confirmed_by_user}
                            disabled={confirmMutation.isPending}
                            onChange={(e) =>
                              confirmMutation.mutate({
                                resultId: r.id,
                                confirmed: e.target.checked,
                              })
                            }
                          />
                          Confirmed
                        </label>
                      )}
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
