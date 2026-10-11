"""
Node: execute_run — run verified scripts with pytest per R13, C.10.
"""

import logging
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def execute_run(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import Script, TestCase, Project, Run
    from app.runner.pytest_runner import PytestRunner
    from datetime import datetime, timezone

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project:
            project.status = "RUNNING"
            project.stage = "execute_run"
            db.commit()

        # Get all PASSED scripts
        passed_scripts = (
            db.query(Script)
            .join(TestCase)
            .filter(TestCase.project_id == project_id, Script.gate_status == "PASSED")
            .all()
        )

        if not passed_scripts:
            logger.info("No verified scripts to run for project %d", project_id)
            return {**state, "stage": "execute_run", "error": None}

        run = Run(
            project_id=project_id,
            kind="EXECUTE",
            status="RUNNING",
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(run)
        db.commit()

        runner = PytestRunner()
        for script in passed_scripts:
            if script.path:
                runner.run_script(script.path, project_id, run.id, db)

        run.status = "DONE"
        run.finished_at = datetime.now(timezone.utc).isoformat()

        # Store run_id in state for triage node
        db.commit()
        logger.info("Execution run %d complete for project %d", run.id, project_id)
        return {**state, "stage": "execute_run", "run_id": run.id, "error": None}
    finally:
        db.close()
