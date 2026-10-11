"""
Node: triage — classify failures per R14, C.9.

Classification order per C.9:
  1. ENV_ISSUE  — check first; skip FLAKY re-run if AUT is unreachable (saves time)
  2. FLAKY      — re-run once; if passes, classify FLAKY
  3. TEST_DRIFT — ResolveError / element-not-found with similar element nearby
  4. PRODUCT_BUG_CANDIDATE — assertion failure on a loaded page
  5. UNKNOWN    — everything else
"""

import logging
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def triage_node(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import RunResult, Run, Script, TestCase, Project
    from app.triage.rules import classify_failure, explain_failure, _base_url_reachable

    project_id = state["project_id"]
    run_id = state.get("run_id")
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project:
            project.stage = "triage"
            db.commit()

        # Get the latest EXECUTE run if run_id not specified in state
        if not run_id:
            latest_run = (
                db.query(Run)
                .filter(Run.project_id == project_id, Run.kind == "EXECUTE")
                .order_by(Run.id.desc())
                .first()
            )
            if not latest_run:
                return {**state, "stage": "triage", "error": None}
            run_id = latest_run.id

        results = db.query(RunResult).filter(RunResult.run_id == run_id).all()

        # C.9 step 1: ENV_ISSUE — check once before processing individual results
        # If the AUT is unreachable, every failure is ENV_ISSUE; no re-runs needed.
        aut_reachable = _base_url_reachable(project.base_url) if project else True

        for result in results:
            if result.outcome == "PASSED":
                result.classification = None
                result.explanation = None
                db.commit()
                continue
            if result.outcome == "SKIPPED":
                result.classification = None
                db.commit()
                continue

            script = db.get(Script, result.script_id)

            # C.9 step 1: ENV_ISSUE takes priority — skip expensive re-run
            if not aut_reachable:
                result.classification = "ENV_ISSUE"
                result.explanation = (
                    "The application under test was not reachable. "
                    "This is an environment issue, not a test or product bug."
                )
                db.commit()
                continue

            # C.9 step 2: FLAKY — re-run once
            if script and script.path:
                from app.runner.pytest_runner import PytestRunner
                runner = PytestRunner()
                rerun_results = runner.run_script(script.path, project_id, run_id, db)
                if rerun_results and all(r.outcome == "PASSED" for r in rerun_results):
                    result.classification = "FLAKY"
                    result.explanation = (
                        "Test passed on immediate re-run, indicating intermittent / flaky behaviour."
                    )
                    db.commit()
                    continue

            # C.9 steps 3-5: deterministic classification (TEST_DRIFT / BUG / UNKNOWN)
            classification, raw_explanation = classify_failure(result, project, db)
            result.classification = classification

            # LLM writes a human-readable explanation for non-trivial classifications
            if classification in ("PRODUCT_BUG_CANDIDATE", "UNKNOWN", "TEST_DRIFT"):
                try:
                    tc = db.get(TestCase, script.test_case_id) if script else None
                    result.explanation = explain_failure(result, tc, db, project_id)
                except Exception:
                    logger.warning("LLM explanation failed for result %d; using raw.", result.id)
                    result.explanation = raw_explanation
            else:
                result.explanation = raw_explanation

            db.commit()

        logger.info("Triage complete for run %d (project %d)", run_id, project_id)
        return {**state, "stage": "triage", "error": None}
    finally:
        db.close()
