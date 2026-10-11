"""
Node: review_tests — interrupt node that waits for human approval per R10.3.
"""

import logging
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def review_tests(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import TestCase, Project

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project:
            project.status = "AWAITING_TEST_REVIEW"
            project.stage = "review_tests"
            db.commit()

        approved = db.query(TestCase).filter(
            TestCase.project_id == project_id,
            TestCase.status == "APPROVED",
        ).count()

        if approved == 0:
            # No approved tests yet — interrupt and wait
            from langgraph.types import interrupt
            interrupt("awaiting_test_review")

        logger.info("Project %d has %d approved test cases, proceeding", project_id, approved)
        return {**state, "stage": "review_tests", "error": None}
    finally:
        db.close()
