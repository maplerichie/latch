import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.errors import api_error
from app.models import SessionToken, User
from app.schemas import UserOut

SESSION_COOKIE = "latch_session"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def create_session(db: Session, response: Response, user: User) -> None:
    settings = get_settings()
    raw = secrets.token_urlsafe(32)
    db.add(
        SessionToken(
            token_hash=hash_token(raw),
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(days=settings.session_ttl_days),
        )
    )
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        raw,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session(db: Session, request: Request, response: Response) -> None:
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        token = db.scalar(select(SessionToken).where(SessionToken.token_hash == hash_token(raw)))
        if token:
            db.delete(token)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    token = db.scalar(select(SessionToken).where(SessionToken.token_hash == hash_token(raw)))
    if not token or aware(token.expires_at) <= datetime.now(UTC):
        return None
    return None if token.user.is_suspended else token.user


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if not user:
        raise api_error(401, "authentication_required", "Sign in to continue.")
    return user


def get_verified_user(user: User = Depends(get_current_user)) -> User:
    if not user.verified_at:
        raise api_error(403, "email_not_verified", "Verify your email before downloading.")
    return user


def get_admin_user(user: User = Depends(get_verified_user)) -> User:
    if not user.is_superuser:
        raise api_error(403, "admin_required", "Administrator access is required.")
    return user


def serialize_user(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, verified=bool(user.verified_at), is_superuser=user.is_superuser, is_suspended=user.is_suspended)
