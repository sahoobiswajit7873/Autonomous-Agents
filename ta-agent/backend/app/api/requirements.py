"""
Requirements API endpoints.
"""

import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db.models import Project, Requirement, User
from app.db.session import get_db
from app.deps import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(tags=["requirements"])


class RequirementOut(BaseModel):
    id: int
    req_key: str
    title: str
    text: str
    source_chunk_ids: list[str]
    source_quote: str

    model_config = ConfigDict(from_attributes=True)


@router.get("/projects/{project_id}/requirements", response_model=list[RequirementOut])
def list_requirements(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if not project or project.user_id != current_user.id:
        raise HTTPException(
            status_code=404,
            detail={"detail": "Project not found.", "code": "NOT_FOUND"},
        )

    reqs = db.query(Requirement).filter(
        Requirement.project_id == project_id,
        Requirement.status == "ACTIVE",
    ).all()

    return [
        {
            "id": r.id,
            "req_key": r.req_key,
            "title": r.title,
            "text": r.text,
            "source_chunk_ids": json.loads(r.source_chunk_ids),
            "source_quote": r.source_quote,
        }
        for r in reqs
    ]
