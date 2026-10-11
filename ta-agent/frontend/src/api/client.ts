/**
 * API client wrapper per C.12.
 * Sets credentials: 'include' and X-Requested-With: ta-web on every request.
 * Parses {detail, code} errors and redirects to /login on 401.
 */

const BASE = '/api';

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(message: string, code: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  isFormData?: boolean,
): Promise<T> {
  const headers: Record<string, string> = {
    'X-Requested-With': 'ta-web',
  };

  if (body && !isFormData) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${BASE}${path}`, {
    method,
    credentials: 'include',
    headers,
    body: body
      ? isFormData
        ? (body as FormData)
        : JSON.stringify(body)
      : undefined,
  });

  if (res.status === 401) {
    window.location.href = '/login';
    throw new ApiError('Not authenticated', 'NOT_AUTHENTICATED', 401);
  }

  if (!res.ok) {
    let detail = 'Request failed';
    let code = 'UNKNOWN';
    try {
      const err = await res.json();
      if (err.detail && typeof err.detail === 'object') {
        detail = err.detail.detail || detail;
        code = err.detail.code || code;
      } else if (err.detail) {
        detail = err.detail;
      }
    } catch {
      // ignore parse error
    }
    throw new ApiError(detail, code, res.status);
  }

  if (res.status === 204) {
    return undefined as unknown as T;
  }

  return res.json() as Promise<T>;
}

// Auth
export const api = {
  register: (email: string, password: string) =>
    request<{ id: number; email: string }>('POST', '/auth/register', { email, password }),

  login: (email: string, password: string) =>
    request<{ id: number; email: string }>('POST', '/auth/login', { email, password }),

  logout: () => request<void>('POST', '/auth/logout'),

  me: () => request<{ id: number; email: string }>('GET', '/auth/me'),

  // Projects
  listProjects: () => request<import('./types').ProjectSummary[]>('GET', '/projects'),

  getProject: (id: number) => request<import('./types').ProjectDetail>('GET', `/projects/${id}`),

  createProject: (form: FormData) =>
    request<import('./types').ProjectDetail>('POST', '/projects', form, true),

  // Documents
  uploadDocument: (projectId: number, form: FormData) =>
    request<import('./types').DocumentOut>('POST', `/projects/${projectId}/documents`, form, true),

  // Jobs
  getJob: (projectId: number) => request<import('./types').JobOut>('GET', `/projects/${projectId}/job`),

  // Requirements
  getRequirements: (projectId: number) =>
    request<import('./types').RequirementOut[]>('GET', `/projects/${projectId}/requirements`),

  // Clarifications
  getClarifications: (projectId: number) =>
    request<import('./types').ClarificationOut[]>('GET', `/projects/${projectId}/clarifications`),

  answerClarification: (projectId: number, cid: number, answer: string) =>
    request<import('./types').ClarificationOut>('PUT', `/projects/${projectId}/clarifications/${cid}`, { answer }),

  submitClarifications: (projectId: number) =>
    request<import('./types').JobOut>('POST', `/projects/${projectId}/clarifications/submit`),

  // Test cases
  getTestCases: (projectId: number) =>
    request<import('./types').TestCaseOut[]>('GET', `/projects/${projectId}/test-cases`),

  updateTestCase: (projectId: number, tcId: number, patch: Record<string, unknown>) =>
    request<import('./types').TestCaseOut>('PATCH', `/projects/${projectId}/test-cases/${tcId}`, patch),

  submitTestReview: (projectId: number) =>
    request<import('./types').JobOut>('POST', `/projects/${projectId}/test-cases/submit`),

  // Runs
  triggerRerun: (projectId: number) =>
    request<import('./types').JobOut>('POST', `/projects/${projectId}/runs`),

  listRuns: (projectId: number) =>
    request<import('./types').RunSummary[]>('GET', `/projects/${projectId}/runs`),

  getRun: (runId: number) => request<import('./types').RunDetail>('GET', `/runs/${runId}`),

  confirmResult: (runId: number, resultId: number, confirmed: boolean) =>
    request<import('./types').ResultOut>('POST', `/runs/${runId}/results/${resultId}/confirm`, { confirmed }),

  // Report
  getReport: (projectId: number) =>
    request<import('./types').ReportOut>('GET', `/projects/${projectId}/report`),
};
