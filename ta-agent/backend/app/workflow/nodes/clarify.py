"""
Node: clarify — interrupt node that waits for user answers to clarification questions.
Per R8 and C.2.
"""

import logging
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def clarify(state: WorkflowState) -> WorkflowState:
    """
    Check if there are unanswered clarifications.
    If yes, interrupt and wait. If no, proceed.
    This node is called by LangGraph; the actual interrupt is managed by the graph definition.
    """
    from app.db.session import SessionLocal
    from app.db.models import Clarification, Project

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project:
            project.stage = "clarify"
            db.commit()

        unanswered = db.query(Clarification).filter(
            Clarification.project_id == project_id,
            Clarification.answer == None,
        ).count()

        if unanswered > 0:
            # Update project status
            if project:
                project.status = "AWAITING_CLARIFICATION"
                db.commit()
            logger.info("Project %d has %d unanswered clarifications", project_id, unanswered)
            # The LangGraph interrupt mechanism will pause here
            from langgraph.types import interrupt
            interrupt("awaiting_clarification")

        logger.info("No unanswered clarifications for project %d, proceeding", project_id)
        return {**state, "stage": "clarify", "error": None}
    finally:
        db.close()
