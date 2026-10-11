"""
Spike S3: Mini end-to-end test on demo app.
Run: DEMO_APP_URL=http://localhost:8080 python -m spikes.s3_mini_e2e

Generates, verifies, and runs 5 test cases on the demo app.
Then runs with each bug flag. Records results in spike-report.md.
"""

import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

DEMO_URL = os.environ.get("DEMO_APP_URL", "http://localhost:8080")
BUG_FLAGS = ["wrong_total", "no_error_banner", "submit_disabled", "login_accepts_any_password"]


def main():
    from pathlib import Path
    from app.db.session import SessionLocal, init_db
    from app.db.models import Project, ProjectCredentials, Document, TestCase
    from app.core.crypto import encrypt
    from app.ingest.parsers import parse_document
    from app.ingest.chunker import chunk_document
    from app.ingest.indexer import index_document
    from app.workflow.nodes.extract_requirements import extract_requirements
    from app.workflow.nodes.explore_app import explore_app
    from app.workflow.nodes.design_tests import design_tests
    from app.workflow.state import WorkflowState
    from datetime import datetime, timezone

    init_db()
    db = SessionLocal()

    try:
        # Ensure a test user exists (user_id=1)
        from app.db.models import User
        from app.core.security import hash_password
        from datetime import datetime, timezone as _tz
        user = db.get(User, 1)
        if not user:
            user = User(
                id=1,
                email="spike@example.com",
                password_hash=hash_password("spikepw123"),
                created_at=datetime.now(_tz.utc).isoformat(),
            )
            db.add(user)
            db.commit()

        # Create a test project
        project = Project(
            user_id=1,  # Assumes a user exists; create one if not
            name="S3 Mini E2E",
            base_url=DEMO_URL,
            status="CREATED",
        )
        db.add(project)
        db.flush()

        creds = ProjectCredentials(
            project_id=project.id,
            username_enc=encrypt("user@example.com"),
            password_enc=encrypt("password123"),
        )
        db.add(creds)
        db.commit()

        # Parse SRS
        srs_path = Path(__file__).parent.parent.parent / "demo_app" / "SRS_sample.md"
        sections = parse_document(str(srs_path))

        doc = Document(
            project_id=project.id,
            filename="SRS_sample.md",
            stored_path=str(srs_path),
            doc_type="SRS",
            status="UPLOADED",
        )
        db.add(doc)
        db.flush()

        all_chunks = chunk_document(sections, doc.id)

        index_document(db, project.id, doc.id, "SRS", all_chunks)
        doc.status = "PARSED"
        db.commit()

        state = WorkflowState(project_id=project.id, run_id=None, stage="extract_requirements", error=None)

        # Extract requirements
        logger.info("Extracting requirements...")
        state = extract_requirements(state)
        if state.get("error"):
            logger.error("Extraction failed: %s", state["error"])
            return

        # Explore app
        logger.info("Exploring app...")
        state = explore_app(state)
        if state.get("error"):
            logger.error("Exploration failed: %s", state["error"])
            return

        # Design tests
        logger.info("Designing tests...")
        state = design_tests(state)

        tcs = db.query(TestCase).filter(TestCase.project_id == project.id).all()
        logger.info("Generated %d test cases", len(tcs))

        # Approve first 5
        for tc in tcs[:5]:
            tc.status = "APPROVED"
        db.commit()

        # Generate scripts
        from app.workflow.nodes.generate_scripts import generate_scripts
        state = generate_scripts(state)

        # Run baseline (no bug)
        from app.runner.pytest_runner import PytestRunner
        from app.db.models import Script, Run
        scripts = db.query(Script).filter(
            Script.test_case_id.in_([tc.id for tc in tcs[:5]])
        ).all()

        passed_scripts = [s for s in scripts if s.gate_status == "PASSED" and s.path]
        logger.info("%d scripts passed verification", len(passed_scripts))

        runner = PytestRunner()
        run = Run(project_id=project.id, kind="EXECUTE", status="RUNNING",
                  started_at=datetime.now(timezone.utc).isoformat())
        db.add(run)
        db.commit()

        all_results = []
        for s in passed_scripts:
            res = runner.run_script(s.path, project.id, run.id, db)
            all_results.extend(res)

        run.status = "DONE"
        run.finished_at = datetime.now(timezone.utc).isoformat()
        db.commit()

        baseline_pass = sum(1 for r in all_results if r.outcome == "PASSED")
        baseline_total = len(all_results)
        stability_rate = f"{100*baseline_pass//baseline_total if baseline_total else 0}%"
        logger.info("Baseline: %d/%d passed (stability: %s)", baseline_pass, baseline_total, stability_rate)

        # Run with each bug flag
        bug_results = {}
        for bug in BUG_FLAGS:
            os.environ["BUG"] = bug
            logger.info("Running with BUG=%s...", bug)
            run_b = Run(project_id=project.id, kind="EXECUTE", status="RUNNING",
                        started_at=datetime.now(timezone.utc).isoformat())
            db.add(run_b)
            db.commit()
            bug_res = []
            for s in passed_scripts:
                res = runner.run_script(s.path, project.id, run_b.id, db)
                bug_res.extend(res)
            run_b.status = "DONE"
            run_b.finished_at = datetime.now(timezone.utc).isoformat()
            db.commit()
            failed = sum(1 for r in bug_res if r.outcome in ("FAILED", "ERROR"))
            bug_results[bug] = {"total": len(bug_res), "failed": failed}
            os.environ.pop("BUG", None)

        print("\n=== S3 MINI E2E RESULTS ===")
        print(f"Stability pass rate: {stability_rate}")
        print(f"Bugs detected:")
        for bug, res in bug_results.items():
            detected = "YES" if res["failed"] > 0 else "NO"
            print(f"  {bug}: {detected} ({res['failed']}/{res['total']} failed)")

    finally:
        db.close()


if __name__ == "__main__":
    main()
