"""
Runs API — per R13, R14, C.4.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.models import Job, Project, Run, RunResult, Script, TestCase, User
from app.db.session import get_db
from app.deps import get_current_user, require_csrf

logger = logging.getLogger(__name__)
router = APIRouter(tags=["runs"])


class ResultOut(BaseModel):
    id: int
    tc_key: str
    title: str
    outcome: str
    duration_ms: Optional[int]
    error: Optional[str]
    classification: Optional[str]
    explanation: Optional[str]
    has_trace: bool
    has_screenshot: bool
    confirmed_by_user: bool


class RunSummary(BaseModel):
    id: int
    kind: str
    status: str
    started_at: Optional[str]
    finished_at: Optional[str]
    passed: int
    failed: int


class RunDetail(RunSummary):
    results: list[ResultOut]


class JobOut(BaseModel):
    id: int
    type: str
    status: str
    stage: Optional[str]
    message: Optional[str]
    updated_at: str


@router.post(
    "/projects/{project_id}/runs",
    status_code=202,
    response_model=JobOut,
    dependencies=[Depends(require_csrf)],
)
def trigger_rerun(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_owned_project(project_id, current_user, db)
    now = datetime.now(timezone.utc).isoformat()
    job = Job(
        project_id=project_id,
        type="rerun",
        status="QUEUED",
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return {
        "id": job.id,
        "type": job.type,
        "status": job.status,
        "stage": job.stage,
        "message": job.message,
        "updated_at": job.updated_at,
    }


@router.get("/projects/{project_id}/runs", response_model=list[RunSummary])
def list_runs(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_project(project_id, current_user, db)
    runs = db.query(Run).filter(Run.project_id == project_id).order_by(Run.id.desc()).all()
    return [_run_summary(r, db) for r in runs]


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail={"detail": "Run not found.", "code": "NOT_FOUND"})

    project = db.get(Project, run.project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail={"detail": "Run not found.", "code": "NOT_FOUND"})

    results = db.query(RunResult).filter(RunResult.run_id == run_id).all()
    summary = _run_summary(run, db)
    return {
        **summary,
        "results": [_result_out(r, db) for r in results],
    }


@router.get("/runs/{run_id}/results/{result_id}/artifact/{kind}")
def get_artifact(
    run_id: int,
    result_id: int,
    kind: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if kind not in ("trace", "screenshot"):
        raise HTTPException(status_code=400, detail={"detail": "Invalid artifact kind.", "code": "VALIDATION_ERROR"})

    result = db.get(RunResult, result_id)
    if not result or result.run_id != run_id:
        raise HTTPException(status_code=404, detail={"detail": "Result not found.", "code": "NOT_FOUND"})

    run = db.get(Run, run_id)
    project = db.get(Project, run.project_id) if run else None
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail={"detail": "Result not found.", "code": "NOT_FOUND"})

    path = result.trace_path if kind == "trace" else result.screenshot_path
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail={"detail": "Artifact not found.", "code": "NOT_FOUND"})

    return FileResponse(path)


@router.post(
    "/runs/{run_id}/results/{result_id}/confirm",
    response_model=ResultOut,
    dependencies=[Depends(require_csrf)],
)
def confirm_result(
    run_id: int,
    result_id: int,
    body: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = db.get(RunResult, result_id)
    if not result or result.run_id != run_id:
        raise HTTPException(status_code=404, detail={"detail": "Result not found.", "code": "NOT_FOUND"})

    run = db.get(Run, run_id)
    project = db.get(Project, run.project_id) if run else None
    if not project or project.user_id != current_user.id:
        raise HTTPException(status_code=404, detail={"detail": "Result not found.", "code": "NOT_FOUND"})

    result.confirmed_by_user = 1 if body.get("confirmed") else 0
    db.commit()
    return _result_out(result, db)


@router.get("/projects/{project_id}/job", response_model=JobOut)
def get_latest_job(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_project(project_id, current_user, db)
    job = db.query(Job).filter(Job.project_id == project_id).order_by(Job.id.desc()).first()
    if not job:
        raise HTTPException(status_code=404, detail={"detail": "No job found.", "code": "NOT_FOUND"})
    return {
        "id": job.id,
        "type": job.type,
        "status": job.status,
        "stage": job.stage,
        "message": job.message,
        "updated_at": job.updated_at,
    }


@router.get("/projects/{project_id}/report")
def get_report(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.db.models import Requirement, LLMCall
    _get_owned_project(project_id, current_user, db)

    reqs = db.query(Requirement).filter(
        Requirement.project_id == project_id,
        Requirement.status == "ACTIVE",
    ).all()
    total_reqs = len(reqs)

    # Requirements with at least one passed test
    covered_keys: set[str] = set()
    all_tcs = db.query(TestCase).filter(TestCase.project_id == project_id).all()
    scripts_by_tc = {}
    for tc in all_tcs:
        scripts = db.query(Script).filter(Script.test_case_id == tc.id, Script.gate_status == "PASSED").all()
        scripts_by_tc[tc.tc_key] = scripts

    latest_run = (
        db.query(Run)
        .filter(Run.project_id == project_id, Run.kind == "EXECUTE")
        .order_by(Run.id.desc())
        .first()
    )

    outcomes: dict[str, int] = {}
    classifications: dict[str, int] = {}
    if latest_run:
        results = db.query(RunResult).filter(RunResult.run_id == latest_run.id).all()
        for r in results:
            outcomes[r.outcome] = outcomes.get(r.outcome, 0) + 1
            if r.classification:
                classifications[r.classification] = classifications.get(r.classification, 0) + 1
            if r.outcome == "PASSED":
                script = db.get(Script, r.script_id)
                if script:
                    tc_obj = db.get(TestCase, script.test_case_id)
                    if tc_obj:
                        covered_keys.add(tc_obj.req_key)

    uncovered = [r.req_key for r in reqs if r.req_key not in covered_keys]

    blocked_scripts = []
    for tc in all_tcs:
        blocked = db.query(Script).filter(
            Script.test_case_id == tc.id,
            Script.gate_status == "BLOCKED",
        ).all()
        for s in blocked:
            blocked_scripts.append({"tc_key": tc.tc_key, "reason": s.block_reason or ""})

    # LLM usage
    llm_calls = db.query(LLMCall).filter(LLMCall.project_id == project_id).all()
    tokens_in = sum(c.tokens_in or 0 for c in llm_calls)
    tokens_out = sum(c.tokens_out or 0 for c in llm_calls)
    cached_count = sum(1 for c in llm_calls if c.cached)
    invalid_count = sum(1 for c in llm_calls if not c.valid)

    return {
        "project_id": project_id,
        "requirement_coverage": {
            "total": total_reqs,
            "covered": len(covered_keys),
            "uncovered_req_keys": uncovered,
        },
        "outcomes": outcomes,
        "classifications": classifications,
        "blocked_scripts": blocked_scripts,
        "llm_usage": {
            "calls": len(llm_calls),
            "cached": cached_count,
            "invalid": invalid_count,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        },
    }


def _run_summary(run: Run, db: Session) -> dict:
    results = db.query(RunResult).filter(RunResult.run_id == run.id).all()
    passed = sum(1 for r in results if r.outcome == "PASSED")
    failed = sum(1 for r in results if r.outcome in ("FAILED", "ERROR"))
    return {
        "id": run.id,
        "kind": run.kind,
        "status": run.status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "passed": passed,
        "failed": failed,
    }


def _result_out(result: RunResult, db: Session) -> dict:
    script = db.get(Script, result.script_id)
    tc = db.get(TestCase, script.test_case_id) if script else None
    return {
        "id": result.id,
        "tc_key": tc.tc_key if tc else "unknown",
        "title": tc.title if tc else "unknown",
        "outcome": result.outcome,
        "duration_ms": result.duration_ms,
        "error": result.error,
        "classification": result.classification,
        "explanation": result.explanation,
        "has_trace": result.trace_path is not None,
        "has_screenshot": result.screenshot_path is not None,
        "confirmed_by_user": bool(result.confirmed_by_user),
    }


def _get_owned_project(project_id: int, user: User, db: Session) -> Project:
    project = db.get(Project, project_id)
    if not project or project.user_id != user.id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Project not found.", "code": "NOT_FOUND"},
        )
    return project
