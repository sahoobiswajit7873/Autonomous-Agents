"""
Clarifications API endpoints per R8.
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db.models import Clarification, Job, Project, User
from app.db.session import get_db
from app.deps import get_current_user, require_csrf

logger = logging.getLogger(__name__)
router = APIRouter(tags=["clarifications"])


class ClarificationOut(BaseModel):
    id: int
    req_key: Optional[str]
    question: str
    answer: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class JobOut(BaseModel):
    id: int
    type: str
    status: str
    stage: Optional[str]
    message: Optional[str]
    updated_at: str

    model_config = ConfigDict(from_attributes=True)


class AnswerRequest(BaseModel):
    answer: str


@router.get("/projects/{project_id}/clarifications", response_model=list[ClarificationOut])
def list_clarifications(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_project(project_id, current_user, db)
    return db.query(Clarification).filter(Clarification.project_id == project_id).all()


@router.put(
    "/projects/{project_id}/clarifications/{cid}",
    response_model=ClarificationOut,
    dependencies=[Depends(require_csrf)],
)
def answer_clarification(
    project_id: int,
    cid: int,
    body: AnswerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_owned_project(project_id, current_user, db)
    clar = db.get(Clarification, cid)
    if not clar or clar.project_id != project_id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Clarification not found.", "code": "NOT_FOUND"},
        )
    clar.answer = body.answer
    db.commit()
    db.refresh(clar)
    return clar


@router.post(
    "/projects/{project_id}/clarifications/submit",
    status_code=202,
    response_model=JobOut,
    dependencies=[Depends(require_csrf)],
)
def submit_clarifications(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_owned_project(project_id, current_user, db)
    if project.status != "AWAITING_CLARIFICATION":
        raise HTTPException(
            status_code=409,
            detail={"detail": "Project is not awaiting clarification.", "code": "NOT_AWAITING_CLARIFICATION"},
        )

    # Store user answers as chunks
    from app.ingest.indexer import add_user_answer_chunk
    unanswered = db.query(Clarification).filter(
        Clarification.project_id == project_id,
        Clarification.answer != None,
    ).all()
    for c in unanswered:
        if c.answer:
            add_user_answer_chunk(db, project_id, c.question, c.answer, c.id)

    now = datetime.now(timezone.utc).isoformat()
    job = Job(
        project_id=project_id,
        type="resume_after_clarification",
        status="QUEUED",
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _get_owned_project(project_id: int, user: User, db: Session) -> Project:
    project = db.get(Project, project_id)
    if not project or project.user_id != user.id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Project not found.", "code": "NOT_FOUND"},
        )
    return project
