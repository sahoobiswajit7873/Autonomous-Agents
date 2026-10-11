"""
Test cases API — per R10.3, R10.4, C.4.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.models import Job, Project, TestCase, User
from app.db.session import get_db
from app.deps import get_current_user, require_csrf

logger = logging.getLogger(__name__)
router = APIRouter(tags=["testcases"])


class ExpectedItemOut(BaseModel):
    kind: str
    text: Optional[str]
    target_description: Optional[str]
    source_chunk_id: str
    source_quote: str


class TestCaseOut(BaseModel):
    id: int
    tc_key: str
    req_key: str
    title: str
    type: str
    priority: str
    preconditions: list[str]
    steps: list[str]
    expected: list[ExpectedItemOut]
    data: Optional[dict]
    status: str


class TestCasePatch(BaseModel):
    title: Optional[str] = None
    steps: Optional[list[str]] = None
    expected: Optional[list[dict]] = None
    status: Optional[str] = None


class JobOut(BaseModel):
    id: int
    type: str
    status: str
    stage: Optional[str]
    message: Optional[str]
    updated_at: str


@router.get("/projects/{project_id}/test-cases", response_model=list[TestCaseOut])
def list_test_cases(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_project(project_id, current_user, db)
    tcs = db.query(TestCase).filter(TestCase.project_id == project_id).all()
    return [_tc_out(tc) for tc in tcs]


@router.patch(
    "/projects/{project_id}/test-cases/{tcid}",
    response_model=TestCaseOut,
    dependencies=[Depends(require_csrf)],
)
def update_test_case(
    project_id: int,
    tcid: int,
    body: TestCasePatch,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_project(project_id, current_user, db)
    tc = db.get(TestCase, tcid)
    if not tc or tc.project_id != project_id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Test case not found.", "code": "NOT_FOUND"},
        )

    if body.title is not None:
        tc.title = body.title
    if body.steps is not None:
        tc.steps = json.dumps(body.steps)
    if body.expected is not None:
        tc.expected = json.dumps(body.expected)
    if body.status is not None:
        if body.status not in ("APPROVED", "REJECTED", "DRAFT"):
            raise HTTPException(
                status_code=422,
                detail={"detail": f"Invalid status: {body.status}", "code": "VALIDATION_ERROR"},
            )
        tc.status = body.status

    db.commit()
    db.refresh(tc)
    return _tc_out(tc)


@router.post(
    "/projects/{project_id}/test-cases/submit",
    status_code=202,
    response_model=JobOut,
    dependencies=[Depends(require_csrf)],
)
def submit_test_review(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_owned_project(project_id, current_user, db)
    if project.status != "AWAITING_TEST_REVIEW":
        raise HTTPException(
            status_code=409,
            detail={"detail": "Project is not awaiting test review.", "code": "NOT_AWAITING_REVIEW"},
        )

    approved = db.query(TestCase).filter(
        TestCase.project_id == project_id,
        TestCase.status == "APPROVED",
    ).count()
    if approved == 0:
        raise HTTPException(
            status_code=422,
            detail={"detail": "No approved test cases.", "code": "NO_APPROVED_TESTS"},
        )

    now = datetime.now(timezone.utc).isoformat()
    job = Job(
        project_id=project_id,
        type="resume_after_review",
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


def _tc_out(tc: TestCase) -> dict:
    return {
        "id": tc.id,
        "tc_key": tc.tc_key,
        "req_key": tc.req_key,
        "title": tc.title,
        "type": tc.type,
        "priority": tc.priority,
        "preconditions": json.loads(tc.preconditions),
        "steps": json.loads(tc.steps),
        "expected": json.loads(tc.expected),
        "data": json.loads(tc.data) if tc.data else None,
        "status": tc.status,
    }


def _get_owned_project(project_id: int, user: User, db: Session) -> Project:
    project = db.get(Project, project_id)
    if not project or project.user_id != user.id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Project not found.", "code": "NOT_FOUND"},
        )
    return project
