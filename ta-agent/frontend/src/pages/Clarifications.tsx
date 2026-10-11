import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../api/client'
import Nav from '../components/Nav'
import type { ClarificationOut } from '../api/types'

export default function Clarifications() {
  const { id } = useParams<{ id: string }>()
  const projectId = Number(id)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: () => api.me() })

  const { data: clarifications, isLoading } = useQuery({
    queryKey: ['clarifications', projectId],
    queryFn: () => api.getClarifications(projectId),
  })

  const [answers, setAnswers] = useState<Record<number, string>>({})
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitSuccess, setSubmitSuccess] = useState(false)

  const saveMutation = useMutation({
    mutationFn: ({ cid, answer }: { cid: number; answer: string }) =>
      api.answerClarification(projectId, cid, answer),
  })

  const submitMutation = useMutation({
    mutationFn: () => api.submitClarifications(projectId),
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

  const handleSave = (clar: ClarificationOut) => {
    const answer = answers[clar.id] ?? clar.answer ?? ''
    saveMutation.mutate({ cid: clar.id, answer })
  }

  if (isLoading) return (
    <>
      <Nav email={user?.email} />
      <div className="page-container"><div className="loading"><span className="spinner" />Loading…</div></div>
    </>
  )

  const allAnswered = clarifications?.every(
    (c) => (answers[c.id] ?? c.answer ?? '').trim().length > 0
  ) ?? false

  return (
    <>
      <Nav email={user?.email} />
      <div className="page-container" style={{ maxWidth: 760 }}>
        <div className="page-header">
          <h1>Clarification Questions</h1>
        </div>
        <p style={{ color: '#6b7280', marginTop: 0 }}>
          Answer all questions below, then submit to continue the analysis.
        </p>

        {submitError && <div className="alert alert-error">{submitError}</div>}
        {submitSuccess && <div className="alert alert-success">Answers submitted — resuming workflow…</div>}

        {clarifications?.length === 0 && (
          <div className="card" style={{ color: '#6b7280' }}>No clarification questions.</div>
        )}

        {clarifications?.map((clar) => (
          <div className="card" key={clar.id}>
            {clar.req_key && (
              <span className="badge badge-draft" style={{ marginBottom: 8, display: 'inline-block' }}>
                {clar.req_key}
              </span>
            )}
            <p style={{ margin: '0 0 10px', fontWeight: 500 }}>{clar.question}</p>
            <div className="form-group" style={{ marginBottom: 8 }}>
              <label htmlFor={`answer-${clar.id}`} className="visually-hidden">Answer</label>
              <textarea
                id={`answer-${clar.id}`}
                rows={3}
                style={{ resize: 'vertical' }}
                defaultValue={clar.answer ?? ''}
                onChange={(e) => setAnswers((prev) => ({ ...prev, [clar.id]: e.target.value }))}
                placeholder="Your answer…"
              />
            </div>
            <button
              className="btn btn-sm btn-secondary"
              onClick={() => handleSave(clar)}
              disabled={saveMutation.isPending}
            >
              Save answer
            </button>
            {saveMutation.isSuccess && <span style={{ marginLeft: 8, fontSize: 12, color: '#16a34a' }}>Saved</span>}
          </div>
        ))}

        <button
          className="btn btn-primary"
          onClick={() => submitMutation.mutate()}
          disabled={!allAnswered || submitMutation.isPending}
          style={{ marginTop: 8 }}
        >
          {submitMutation.isPending ? 'Submitting…' : 'Submit answers & continue'}
        </button>
      </div>
    </>
  )
}
