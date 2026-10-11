"""
Document upload endpoint per R4.
"""

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db.models import Document, Job, Project, User
from app.db.session import get_db
from app.deps import get_current_user, require_csrf
from app.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["documents"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}
ALLOWED_DOC_TYPES = {"BRS", "SRS", "HLD", "LLD", "OTHER"}

STAGES_BEFORE_INGESTION = {"CREATED", "INGESTING"}


class DocumentOut(BaseModel):
    id: int
    filename: str
    doc_type: str
    status: str
    error: Optional[str]

    model_config = ConfigDict(from_attributes=True)


@router.post("/projects/{project_id}/documents", status_code=201, response_model=DocumentOut, dependencies=[Depends(require_csrf)])
async def upload_document(
    project_id: int,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    project = db.get(Project, project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Project not found.", "code": "NOT_FOUND"},
        )

    if project.status not in STAGES_BEFORE_INGESTION:
        raise HTTPException(
            status_code=409,
            detail={"detail": "Cannot add documents after ingestion has completed.", "code": "STAGE_PASSED"},
        )

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail={"detail": f"Unsupported file type: {suffix}", "code": "UNSUPPORTED_FILE_TYPE"},
        )
    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(
            status_code=422,
            detail={"detail": f"Invalid doc_type: {doc_type}", "code": "UNSUPPORTED_FILE_TYPE"},
        )

    contents = await file.read()
    # Guard: reject empty or suspiciously tiny files
    if len(contents) < 10:
        raise HTTPException(
            status_code=422,
            detail={"detail": f"File {file.filename} is empty or too small.", "code": "FILE_TOO_SMALL"},
        )
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(contents) > max_bytes:
        raise HTTPException(
            status_code=422,
            detail={"detail": f"File exceeds {settings.max_upload_mb} MB limit.", "code": "FILE_TOO_LARGE"},
        )

    # Save under data/uploads/{user_id}/{project_id}/ for clean user segregation
    upload_dir = Path(settings.uploads_path) / str(current_user.id) / str(project_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4()}{suffix}"
    stored_path = upload_dir / stored_name
    stored_path.write_bytes(contents)

    doc = Document(
        project_id=project_id,
        filename=file.filename or stored_name,
        stored_path=str(stored_path),
        doc_type=doc_type,
        status="UPLOADED",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return doc
