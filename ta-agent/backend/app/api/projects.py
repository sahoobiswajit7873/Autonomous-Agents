"""
Projects API — per R3, C.4.
"""

import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db.models import Document, Job, Project, ProjectCredentials, User
from app.db.session import get_db
from app.deps import get_current_user, require_csrf
from app.core.crypto import encrypt
from app.core.url_safety import validate_target_url
from app.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/projects", tags=["projects"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}
ALLOWED_DOC_TYPES = {"BRS", "SRS", "HLD", "LLD", "OTHER"}


class DocumentOut(BaseModel):
    id: int
    filename: str
    doc_type: str
    status: str
    error: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class ProjectSummary(BaseModel):
    id: int
    name: str
    base_url: str
    status: str
    stage: Optional[str]
    created_at: str

    model_config = ConfigDict(from_attributes=True)


class ProjectDetail(ProjectSummary):
    documents: list[DocumentOut]
    has_test_credentials: bool
    pending_action: str


@router.get("", response_model=list[ProjectSummary])
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    projects = db.query(Project).filter(Project.user_id == current_user.id).all()
    return projects


@router.post("", status_code=201, response_model=ProjectDetail, dependencies=[Depends(require_csrf)])
async def create_project(
    name: str = Form(...),
    base_url: str = Form(...),
    test_username: Optional[str] = Form(default=None),
    test_password: Optional[str] = Form(default=None),
    files: list[UploadFile] = File(...),
    doc_types: list[str] = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()

    # Validate URL
    try:
        validate_target_url(base_url)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"detail": str(exc), "code": "URL_NOT_ALLOWED"},
        )

    if len(files) != len(doc_types):
        raise HTTPException(
            status_code=422,
            detail={"detail": "files and doc_types must have the same length.", "code": "VALIDATION_ERROR"},
        )

    # Validate doc types and extensions
    for i, (f, dt) in enumerate(zip(files, doc_types)):
        suffix = Path(f.filename or "").suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=422,
                detail={"detail": f"Unsupported file type: {suffix}", "code": "UNSUPPORTED_FILE_TYPE"},
            )
        if dt not in ALLOWED_DOC_TYPES:
            raise HTTPException(
                status_code=422,
                detail={"detail": f"Invalid doc_type: {dt}", "code": "UNSUPPORTED_FILE_TYPE"},
            )

    project = Project(
        user_id=current_user.id,
        name=name,
        base_url=base_url,
        status="CREATED",
    )
    db.add(project)
    db.flush()  # Get project.id

    # Store credentials
    if test_username:
        creds = ProjectCredentials(
            project_id=project.id,
            username_enc=encrypt(test_username),
            password_enc=encrypt(test_password) if test_password else None,
        )
        db.add(creds)

    # Save files under data/uploads/{user_id}/{project_id}/ for clean user segregation
    upload_dir = Path(settings.uploads_path) / str(current_user.id) / str(project.id)
    upload_dir.mkdir(parents=True, exist_ok=True)

    docs = []
    for f, dt in zip(files, doc_types):
        suffix = Path(f.filename or "").suffix.lower()
        stored_name = f"{uuid.uuid4()}{suffix}"
        stored_path = upload_dir / stored_name

        contents = await f.read()
        # Guard: reject empty or suspiciously tiny files
        if len(contents) < 10:
            raise HTTPException(
                status_code=422,
                detail={"detail": f"File {f.filename} is empty or too small.", "code": "FILE_TOO_SMALL"},
            )
        max_bytes = settings.max_upload_mb * 1024 * 1024
        if len(contents) > max_bytes:
            raise HTTPException(
                status_code=422,
                detail={"detail": f"File {f.filename} exceeds {settings.max_upload_mb} MB limit.", "code": "FILE_TOO_LARGE"},
            )

        stored_path.write_bytes(contents)

        doc = Document(
            project_id=project.id,
            filename=f.filename or stored_name,
            stored_path=str(stored_path),
            doc_type=dt,
            status="UPLOADED",
        )
        db.add(doc)
        docs.append(doc)

    # Enqueue ingest job
    job = Job(
        project_id=project.id,
        type="ingest_and_analyze",
        status="QUEUED",
        created_at=datetime.now(timezone.utc).isoformat(),
        updated_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(job)
    db.commit()
    db.refresh(project)

    return _project_detail(project, docs, db)


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_owned_project(project_id, current_user, db)
    docs = db.query(Document).filter(Document.project_id == project_id).all()
    return _project_detail(project, docs, db)


def _get_owned_project(project_id: int, user: User, db: Session) -> Project:
    project = db.get(Project, project_id)
    if not project or project.user_id != user.id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Project not found.", "code": "NOT_FOUND"},
        )
    return project


def _project_detail(project: Project, docs: list[Document], db: Session) -> dict:
    has_creds = db.get(ProjectCredentials, project.id) is not None
    pending = "NONE"
    if project.status == "AWAITING_CLARIFICATION":
        pending = "CLARIFY"
    elif project.status == "AWAITING_TEST_REVIEW":
        pending = "REVIEW_TESTS"

    return {
        "id": project.id,
        "name": project.name,
        "base_url": project.base_url,
        "status": project.status,
        "stage": project.stage,
        "created_at": project.created_at,
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "doc_type": d.doc_type,
                "status": d.status,
                "error": d.error,
            }
            for d in docs
        ],
        "has_test_credentials": has_creds,
        "pending_action": pending,
    }
