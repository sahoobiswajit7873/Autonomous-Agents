"""
Background worker — polls the jobs table and runs workflows per C.2, R16.
Run: python -m app.worker
"""

import logging
import os
import signal
import time

# Load .env from repo root
_env_path = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
if os.path.exists(_env_path):
    for _line in open(_env_path):
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k, _v)

from datetime import datetime, timezone

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

POLL_INTERVAL = 2.0  # seconds
_running = True


def _handle_signal(signum, frame):
    global _running
    logger.info("Worker received signal %d, shutting down gracefully.", signum)
    _running = False


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


def _process_job(job, db) -> None:
    """Execute a single job based on its type."""
    from app.workflow.graph import run_workflow, resume_workflow
    from app.workflow.nodes.execute_run import execute_run
    from app.workflow.nodes.triage_node import triage_node
    from app.workflow.nodes.report_node import report_node
    from app.db.models import Project
    from app.workflow.state import WorkflowState

    project_id = job.project_id
    job_type = job.type

    def _update_job(status: str, stage: str | None = None, message: str | None = None):
        job.status = status
        job.stage = stage
        job.message = message
        job.updated_at = datetime.now(timezone.utc).isoformat()
        db.commit()

    _update_job("RUNNING")

    try:
        if job_type == "ingest_and_analyze":
            run_workflow(project_id, start_node="ingest_documents")
            _update_job("AWAITING_INPUT", message="Awaiting clarification or test review")

        elif job_type == "resume_after_clarification":
            resume_workflow(project_id)
            _update_job("AWAITING_INPUT", message="Awaiting test review")

        elif job_type == "resume_after_review":
            resume_workflow(project_id)
            _update_job("DONE", message="Workflow completed")

        elif job_type == "rerun":
            state = WorkflowState(project_id=project_id, run_id=None, stage="execute_run", error=None)
            from app.db.session import SessionLocal
            sub_db = SessionLocal()
            try:
                execute_run(state)
                triage_node(state)
                report_node(state)
            finally:
                sub_db.close()
            _update_job("DONE", message="Rerun completed")

        else:
            logger.warning("Unknown job type: %s", job_type)
            _update_job("FAILED", message=f"Unknown job type: {job_type}")

    except Exception as exc:
        logger.exception("Job %d failed: %s", job.id, exc)
        _update_job("FAILED", message=str(exc)[:500])


def run_worker() -> None:
    """Main worker loop."""
    from app.db.session import init_db, SessionLocal
    from app.db.models import Job

    logger.info("Worker starting. Initialising database.")
    init_db()

    logger.info("Worker ready. Polling every %.1fs.", POLL_INTERVAL)
    while _running:
        db = SessionLocal()
        try:
            job = (
                db.query(Job)
                .filter(Job.status == "QUEUED")
                .order_by(Job.id.asc())
                .with_for_update(skip_locked=True)
                .first()
            )
            if job:
                logger.info("Processing job %d (type=%s, project=%d)", job.id, job.type, job.project_id)
                _process_job(job, db)
            else:
                time.sleep(POLL_INTERVAL)
        except Exception:
            logger.exception("Worker loop error")
            time.sleep(POLL_INTERVAL)
        finally:
            db.close()

    logger.info("Worker stopped.")


if __name__ == "__main__":
    run_worker()
