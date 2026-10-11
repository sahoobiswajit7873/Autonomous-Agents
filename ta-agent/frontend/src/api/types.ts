/**
 * API types — must mirror Section C.4 of the spec exactly.
 */

export interface ProjectSummary {
  id: number;
  name: string;
  base_url: string;
  status: string;
  stage: string | null;
  created_at: string;
}

export interface DocumentOut {
  id: number;
  filename: string;
  doc_type: 'BRS' | 'SRS' | 'HLD' | 'LLD' | 'OTHER';
  status: 'UPLOADED' | 'PARSED' | 'FAILED';
  error: string | null;
}

export interface ProjectDetail extends ProjectSummary {
  documents: DocumentOut[];
  has_test_credentials: boolean;
  pending_action: 'NONE' | 'CLARIFY' | 'REVIEW_TESTS';
}

export interface JobOut {
  id: number;
  type: string;
  status: 'QUEUED' | 'RUNNING' | 'AWAITING_INPUT' | 'DONE' | 'FAILED';
  stage: string | null;
  message: string | null;
  updated_at: string;
}

export interface RequirementOut {
  id: number;
  req_key: string;
  title: string;
  text: string;
  source_chunk_ids: string[];
  source_quote: string;
}

export interface ClarificationOut {
  id: number;
  req_key: string | null;
  question: string;
  answer: string | null;
}

export interface ExpectedItem {
  kind: 'expect_text' | 'expect_visible' | 'expect_url';
  text?: string;
  target_description?: string;
  source_chunk_id: string;
  source_quote: string;
}

export interface TestCaseOut {
  id: number;
  tc_key: string;
  req_key: string;
  title: string;
  type: string;
  priority: string;
  preconditions: string[];
  steps: string[];
  expected: ExpectedItem[];
  data: Record<string, string> | null;
  status: 'DRAFT' | 'APPROVED' | 'REJECTED';
}

export interface ResultOut {
  id: number;
  tc_key: string;
  title: string;
  outcome: 'PASSED' | 'FAILED' | 'ERROR' | 'SKIPPED';
  duration_ms: number | null;
  error: string | null;
  classification: 'FLAKY' | 'ENV_ISSUE' | 'TEST_DRIFT' | 'PRODUCT_BUG_CANDIDATE' | 'UNKNOWN' | null;
  explanation: string | null;
  has_trace: boolean;
  has_screenshot: boolean;
  confirmed_by_user: boolean;
}

export interface RunSummary {
  id: number;
  kind: 'VERIFY' | 'EXECUTE';
  status: string;
  started_at: string | null;
  finished_at: string | null;
  passed: number;
  failed: number;
}

export interface RunDetail extends RunSummary {
  results: ResultOut[];
}

export interface ReportOut {
  project_id: number;
  requirement_coverage: {
    total: number;
    covered: number;
    uncovered_req_keys: string[];
  };
  outcomes: Record<string, number>;
  classifications: Record<string, number>;
  blocked_scripts: { tc_key: string; reason: string }[];
  llm_usage: {
    calls: number;
    cached: number;
    invalid: number;
    tokens_in: number;
    tokens_out: number;
  };
}

export interface UserOut {
  id: number;
  email: string;
}

export interface ApiError {
  detail: string;
  code: string;
}
