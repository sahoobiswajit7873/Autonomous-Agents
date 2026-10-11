"""
Node: generate_scripts — script generation loop per R11, C.7.
"""

import json
import logging
from pathlib import Path
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def generate_scripts(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import TestCase, Script, Project
    from app.browser.executor import ScriptExecutor
    from app.browser.emitter import emit_pytest_file
    from app.config import get_settings

    project_id = state["project_id"]
    db = SessionLocal()
    settings = get_settings()

    try:
        project = db.get(Project, project_id)
        if project:
            project.status = "GENERATING"
            project.stage = "generate_scripts"
            db.commit()

        approved_tcs = db.query(TestCase).filter(
            TestCase.project_id == project_id,
            TestCase.status == "APPROVED",
        ).all()

        project_dir = Path(settings.projects_path) / str(project_id)
        project_dir.mkdir(parents=True, exist_ok=True)

        for tc in approved_tcs:
            # Check if already have a valid script
            existing = db.query(Script).filter(
                Script.test_case_id == tc.id,
                Script.gate_status.in_(["PENDING", "PASSED"]),
            ).first()
            if existing and existing.gate_status == "PASSED":
                continue

            executor = ScriptExecutor(db=db, project_id=project_id)
            try:
                actions, block_reason = executor.run(tc)
            except Exception as exc:
                logger.exception("Executor crashed for TC %s", tc.tc_key)
                block_reason = str(exc)
                actions = None

            if block_reason:
                script = Script(
                    test_case_id=tc.id,
                    path=None,
                    actions_json=None,
                    gate_status="BLOCKED",
                    block_reason=block_reason,
                )
                db.add(script)
                db.commit()
                logger.warning("TC %s blocked: %s", tc.tc_key, block_reason)
                continue

            # Emit pytest file
            script_path = project_dir / f"test_{tc.tc_key.lower().replace('-', '_')}.py"
            try:
                emit_pytest_file(tc, actions, str(script_path), project.base_url)
            except Exception as exc:
                logger.exception("Failed to emit script for TC %s", tc.tc_key)
                script = Script(
                    test_case_id=tc.id,
                    path=None,
                    actions_json=json.dumps([a.model_dump() for a in actions] if actions else []),
                    gate_status="BLOCKED",
                    block_reason=f"Emit failed: {exc}",
                )
                db.add(script)
                db.commit()
                continue

            # Lint check
            lint_error = _lint_check(str(script_path))
            if lint_error:
                script = Script(
                    test_case_id=tc.id,
                    path=str(script_path),
                    actions_json=json.dumps([a.model_dump() for a in actions] if actions else []),
                    gate_status="REJECTED_LINT",
                    block_reason=lint_error,
                )
                db.add(script)
                db.commit()
                logger.warning("TC %s lint rejected: %s", tc.tc_key, lint_error)
                continue

            script = Script(
                test_case_id=tc.id,
                path=str(script_path),
                actions_json=json.dumps([a.model_dump() for a in actions] if actions else []),
                gate_status="PENDING",
                block_reason=None,
            )
            db.add(script)
            db.commit()
            logger.info("Generated script for TC %s at %s", tc.tc_key, script_path)

        return {**state, "stage": "generate_scripts", "error": None}
    finally:
        db.close()


def _lint_check(script_path: str) -> str | None:
    """
    Check for forbidden patterns in the emitted script per C.7 / R12.3.
    Forbidden: sleep calls, wait_for_timeout, pytest.skip, always-true assertions,
    absolute XPath selectors.
    Returns an error message string on failure, or None if clean.
    """
    forbidden = [
        ("time.sleep(",        "time.sleep() is forbidden — use Playwright's built-in waits"),
        ("sleep(",             "sleep() is forbidden — use Playwright's built-in waits"),
        ("wait_for_timeout(",  "wait_for_timeout() is forbidden — use network/load-state waits"),
        ("pytest.skip(",       "pytest.skip() is forbidden in generated tests"),
        ("assert True",        "always-true assertion assert True is forbidden"),
        ("expect(True)",       "always-true assertion expect(True) is forbidden"),
        ("expect(False)",      "always-false assertion expect(False) is forbidden"),
        ("//",                 "absolute XPath selectors are forbidden — use role/text locators"),
    ]
    try:
        content = Path(script_path).read_text()
        for pattern, message in forbidden:
            if pattern in content:
                return f"Lint error: {message}"
    except Exception:
        pass
    return None
