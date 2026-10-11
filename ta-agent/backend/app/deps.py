"""
FastAPI dependencies — session auth, CSRF header check.
"""

import logging
from fastapi import Cookie, Header, HTTPException, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.security import decode_session_token

logger = logging.getLogger(__name__)

CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "ta-web"


def require_csrf(x_requested_with: str | None = Header(default=None, alias="X-Requested-With")) -> None:
    """Dependency for state-changing requests: verifies the CSRF header."""
    if x_requested_with != CSRF_VALUE:
        raise HTTPException(
            status_code=403,
            detail={"detail": "CSRF header missing or invalid.", "code": "CSRF_HEADER_MISSING"},
        )


def get_current_user(
    ta_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    """Dependency that returns the current authenticated user or raises 401."""
    from app.db.models import User

    if not ta_session:
        raise HTTPException(
            status_code=401,
            detail={"detail": "Not authenticated.", "code": "NOT_AUTHENTICATED"},
        )
    user_id = decode_session_token(ta_session)
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail={"detail": "Invalid or expired session.", "code": "NOT_AUTHENTICATED"},
        )
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status_code=401,
            detail={"detail": "User not found.", "code": "NOT_AUTHENTICATED"},
        )
    return user
