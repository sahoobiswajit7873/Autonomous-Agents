"""
Node: verify_scripts — run each script 3 times in isolated contexts per R12.
"""

import logging
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def verify_scripts(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import Script, TestCase, Project, Run, RunResult
    from app.runner.pytest_runner import PytestRunner
    from datetime import datetime, timezone

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project:
            project.status = "VERIFYING"
            project.stage = "verify_scripts"
            db.commit()

        # Get all PENDING scripts for the project
        pending_scripts = (
            db.query(Script)
            .join(TestCase)
            .filter(TestCase.project_id == project_id, Script.gate_status == "PENDING")
            .all()
        )

        runner = PytestRunner()

        for script in pending_scripts:
            if not script.path:
                script.gate_status = "BLOCKED"
                script.block_reason = "No script file path"
                db.commit()
                continue

            # Create a VERIFY run
            run = Run(
                project_id=project_id,
                kind="VERIFY",
                status="RUNNING",
                started_at=datetime.now(timezone.utc).isoformat(),
            )
            db.add(run)
            db.commit()

            pass_count = 0
            for attempt in range(3):
                results = runner.run_script(script.path, project_id, run.id, db)
                if results and all(r.outcome == "PASSED" for r in results):
                    pass_count += 1

            run.status = "DONE"
            run.finished_at = datetime.now(timezone.utc).isoformat()
            db.commit()

            if pass_count < 3:
                script.gate_status = "FAILED_STABILITY"
                logger.warning("Script %d failed stability gate (%d/3 passes)", script.id, pass_count)
            else:
                script.gate_status = "PASSED"
                logger.info("Script %d passed stability gate", script.id)
            db.commit()

        return {**state, "stage": "verify_scripts", "error": None}
    finally:
        db.close()
