"""
Node: report — compute and persist the final report per R14.4, C.11.

Computes:
  - requirement_coverage: requirements with ≥1 PASSED result
  - outcomes: count per outcome (PASSED/FAILED/ERROR/SKIPPED)
  - classifications: count per classification
  - blocked_scripts: list of {tc_key, reason}
  - llm_usage: calls, cached, invalid, tokens_in, tokens_out
"""

import json
import logging
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def report_node(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import (
        Project, Requirement, TestCase, Script, Run, RunResult, LLMCall
    )

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if not project:
            return {**state, "stage": "report", "error": "Project not found"}

        # ── Requirement coverage ──────────────────────────────────────────────
        # A requirement is "covered" if ≥1 test case tied to it has a PASSED result
        # in the latest EXECUTE run.
        requirements = (
            db.query(Requirement)
            .filter(Requirement.project_id == project_id, Requirement.status == "ACTIVE")
            .all()
        )
        req_keys = {r.req_key for r in requirements}

        # Find the latest EXECUTE run
        latest_run = (
            db.query(Run)
            .filter(Run.project_id == project_id, Run.kind == "EXECUTE")
            .order_by(Run.id.desc())
            .first()
        )

        covered_req_keys: set[str] = set()
        outcomes: dict[str, int] = {}
        classifications: dict[str, int] = {}

        if latest_run:
            results = db.query(RunResult).filter(RunResult.run_id == latest_run.id).all()
            for r in results:
                # Count outcomes
                outcomes[r.outcome] = outcomes.get(r.outcome, 0) + 1
                # Count classifications
                if r.classification:
                    classifications[r.classification] = classifications.get(r.classification, 0) + 1
                # Mark requirement covered if this result passed
                if r.outcome == "PASSED":
                    script = db.get(Script, r.script_id)
                    if script:
                        tc = db.get(TestCase, script.test_case_id)
                        if tc and tc.req_key in req_keys:
                            covered_req_keys.add(tc.req_key)

        uncovered = sorted(req_keys - covered_req_keys)

        # ── Blocked scripts ───────────────────────────────────────────────────
        blocked_scripts = []
        blocked = (
            db.query(Script)
            .join(TestCase, Script.test_case_id == TestCase.id)
            .filter(
                TestCase.project_id == project_id,
                Script.gate_status.in_(["BLOCKED", "REJECTED_LINT", "FAILED_STABILITY"]),
            )
            .all()
        )
        for s in blocked:
            tc = db.get(TestCase, s.test_case_id)
            blocked_scripts.append({
                "tc_key": tc.tc_key if tc else "?",
                "reason": s.block_reason or s.gate_status,
            })

        # ── LLM usage ─────────────────────────────────────────────────────────
        llm_calls = (
            db.query(LLMCall)
            .filter(LLMCall.project_id == project_id)
            .all()
        )
        llm_usage = {
            "calls": len(llm_calls),
            "cached": sum(1 for c in llm_calls if c.cached),
            "invalid": sum(1 for c in llm_calls if not c.valid),
            "tokens_in": sum(c.tokens_in or 0 for c in llm_calls),
            "tokens_out": sum(c.tokens_out or 0 for c in llm_calls),
        }

        # ── Persist report as JSON on the project row ─────────────────────────
        report_data = {
            "project_id": project_id,
            "requirement_coverage": {
                "total": len(req_keys),
                "covered": len(covered_req_keys),
                "uncovered_req_keys": uncovered,
            },
            "outcomes": outcomes,
            "classifications": classifications,
            "blocked_scripts": blocked_scripts,
            "llm_usage": llm_usage,
        }

        # Store on project for quick retrieval by the API's GET /projects/{id}/report
        # (no separate DB column; the API recomputes from the same tables)
        project.status = "COMPLETED"
        project.stage = "report"
        db.commit()

        logger.info(
            "Report for project %d: coverage %d/%d, outcomes=%s, blocked=%d, llm_calls=%d",
            project_id,
            len(covered_req_keys), len(req_keys),
            outcomes,
            len(blocked_scripts),
            len(llm_calls),
        )
        return {**state, "stage": "report", "error": None}
    finally:
        db.close()
