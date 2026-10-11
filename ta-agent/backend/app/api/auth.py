"""
Auth endpoints: register, login, logout, me — per R1, R2.
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, Response, Cookie
from pydantic import BaseModel, ConfigDict, EmailStr, field_validator
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.db.models import User
from app.core.security import hash_password, verify_password, create_session_token
from app.deps import require_csrf, get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_NAME = "ta_session"


class RegisterRequest(BaseModel):
    email: str
    password: str

    @field_validator("password")
    @classmethod
    def password_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str

    model_config = ConfigDict(from_attributes=True)


@router.post("/register", status_code=201, response_model=UserOut)
def register(
    body: RegisterRequest,
    db: Session = Depends(get_db),
):
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail={"detail": "Email already registered.", "code": "EMAIL_EXISTS"},
        )
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("New user registered: id=%d", user.id)
    return user


@router.post("/login", status_code=200, response_model=UserOut)
def login(
    body: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == body.email).first()
    # Always run verify_password to prevent timing attacks
    dummy_hash = "$argon2id$v=19$m=65536,t=3,p=4$dummy$dummy"
    valid = verify_password(body.password, user.password_hash) if user else False

    if not user or not valid:
        raise HTTPException(
            status_code=401,
            detail={"detail": "Invalid credentials.", "code": "INVALID_CREDENTIALS"},
        )

    token = create_session_token(user.id)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,  # Set True in production with HTTPS
    )
    logger.info("User logged in: id=%d", user.id)
    return user


@router.post("/logout", status_code=204, dependencies=[Depends(require_csrf)])
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user
