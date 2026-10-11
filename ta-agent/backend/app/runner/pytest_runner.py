"""
Pytest runner — executes test scripts as a subprocess per R13, C.10.
Credentials passed as env vars, never as CLI args.
"""

import logging
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 120


class PytestRunner:
    """Runs a single test script file and stores results."""

    def run_script(self, script_path: str, project_id: int, run_id: int, db) -> list:
        """
        Run the script and store RunResult rows.
        Returns list of RunResult objects.
        """
        from app.db.models import RunResult, Script, TestCase
        from app.runner.junit_parser import parse_junit_xml
        from app.db.session import SessionLocal
        from app.core.crypto import decrypt
        from app.db.models import ProjectCredentials

        # Get test credentials
        creds = db.get(ProjectCredentials, project_id)
        aut_username = ""
        aut_password = ""
        if creds and creds.username_enc:
            try:
                aut_username = decrypt(creds.username_enc)
                aut_password = decrypt(creds.password_enc) if creds.password_enc else ""
            except ValueError:
                pass

        from app.db.models import Project
        project = db.get(Project, project_id)
        base_url = project.base_url if project else ""

        with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as f:
            junit_path = f.name

        env = {
            **os.environ,
            "AUT_BASE_URL": base_url,
            "AUT_USERNAME": aut_username,
            "AUT_PASSWORD": aut_password,
            "PYTHONPATH": str(Path(script_path).parent.parent),
        }

        import sys
        python_exe = sys.executable  # use the same Python that is running the worker

        cmd = [
            python_exe, "-m", "pytest",
            script_path,
            f"--junitxml={junit_path}",
            "--tb=short",
            "-v",
            "--tracing=retain-on-failure",
            "--screenshot=only-on-failure",
        ]

        try:
            proc = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
            )
            logger.info("pytest exit code %d for %s", proc.returncode, script_path)
        except subprocess.TimeoutExpired:
            logger.warning("pytest timed out for %s", script_path)
            return []
        except Exception as exc:
            logger.exception("pytest run failed: %s", exc)
            return []

        # Parse JUnit XML
        try:
            test_results = parse_junit_xml(junit_path)
        except Exception:
            logger.exception("Failed to parse JUnit XML: %s", junit_path)
            test_results = []
        finally:
            try:
                os.unlink(junit_path)
            except Exception:
                pass

        # Find the script row
        script_row = db.query(Script).filter(Script.path == script_path).first()
        if not script_row:
            return []

        # Resolve artifact directory: pytest-playwright writes traces/screenshots
        # next to the test file under test-results/<testname>/
        script_dir = Path(script_path).parent
        artifacts_dir = script_dir / "test-results"

        result_rows = []
        for tr in test_results:
            # Look for trace and screenshot artifacts by test name pattern
            trace_path: str | None = None
            screenshot_path: str | None = None
            if artifacts_dir.exists():
                test_name_slug = tr.get("name", "").replace("::", "_").replace("/", "_")
                for candidate in artifacts_dir.rglob("*.zip"):
                    if "trace" in candidate.name.lower():
                        trace_path = str(candidate)
                        break
                for candidate in artifacts_dir.rglob("*.png"):
                    screenshot_path = str(candidate)
                    break

            row = RunResult(
                run_id=run_id,
                script_id=script_row.id,
                outcome=tr["outcome"],
                duration_ms=tr.get("duration_ms"),
                error=tr.get("error"),
                trace_path=trace_path,
                screenshot_path=screenshot_path,
                classification=None,
                explanation=None,
                confirmed_by_user=0,
            )
            db.add(row)
            result_rows.append(row)

        db.commit()
        return result_rows
