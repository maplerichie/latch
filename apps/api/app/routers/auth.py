import secrets
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.errors import api_error
from app.models import CreditAccount, User, VerificationToken
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, ResendVerificationRequest, VerifyRequest
from app.services.captcha import accept_altcha_solution, create_altcha_challenge
from app.services.credits import grant_signup
from app.services.email import send_verification_email
from app.services.rate_limit import rate_limit
from app.services.security import (
    aware,
    clear_session,
    create_session,
    get_optional_user,
    hash_token,
    serialize_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])
password_hash = PasswordHash.recommended()


def issue_verification(db: Session, user: User) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(
        VerificationToken(
            token_hash=hash_token(raw),
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    return raw


def check_captcha(db: Session, token: str | None) -> None:
    settings = get_settings()
    if settings.captcha_provider == "disabled":
        return
    if not token:
        raise api_error(400, "captcha_required", "Complete the signup verification.")
    if settings.captcha_provider == "altcha":
        accept_altcha_solution(db, token)
        return
    try:
        result = httpx.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={"secret": settings.turnstile_secret_key, "response": token},
            timeout=10,
        ).json()
    except httpx.HTTPError:
        raise api_error(503, "captcha_unavailable", "Signup verification is temporarily unavailable.")
    if not result.get("success"):
        raise api_error(400, "captcha_failed", "Signup verification failed. Try again.")


@router.get("/altcha-challenge")
def altcha_challenge(request: Request) -> dict:
    rate_limit(request, "altcha-challenge", 30, 600)
    if get_settings().captcha_provider != "altcha":
        raise api_error(404, "captcha_disabled", "ALTCHA is not enabled.")
    return create_altcha_challenge()


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> AuthResponse:
    rate_limit(request, "register", 5, 3600)
    check_captcha(db, payload.captcha_token)
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise api_error(409, "email_registered", "An account already uses this email. Sign in instead.")
    user = User(email=email, password_hash=password_hash.hash(payload.password))
    db.add(user)
    db.flush()
    db.add(CreditAccount(user_id=user.id, balance=0, reserved=0))
    token = issue_verification(db, user)
    db.commit()
    background_tasks.add_task(send_verification_email, email, token)
    settings = get_settings()
    return AuthResponse(
        user=serialize_user(user),
        verification_required=True,
        dev_verification_token=token if settings.expose_dev_tokens and not settings.is_production else None,
    )


@router.post("/resend-verification")
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    rate_limit(request, "resend-verification", 3, 3600)
    email = str(payload.email).lower()
    user = db.scalar(select(User).where(User.email == email))
    if user and not user.verified_at:
        token = issue_verification(db, user)
        db.commit()
        background_tasks.add_task(send_verification_email, email, token)
    return {"status": "If the account needs verification, a new email has been scheduled."}


@router.post("/verify", response_model=AuthResponse)
def verify(payload: VerifyRequest, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    record = db.scalar(
        select(VerificationToken).where(VerificationToken.token_hash == hash_token(payload.token))
    )
    if not record or record.consumed_at or aware(record.expires_at) <= datetime.now(UTC):
        raise api_error(400, "invalid_verification", "This verification link is invalid or expired.")
    user = db.get(User, record.user_id)
    if not user:
        raise api_error(400, "invalid_verification", "This verification link is invalid.")
    record.consumed_at = datetime.now(UTC)
    if not user.verified_at:
        user.verified_at = datetime.now(UTC)
        grant_signup(db, user, get_settings().signup_credits)
    db.commit()
    create_session(db, response, user)
    return AuthResponse(user=serialize_user(user))


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    rate_limit(request, "login", 10, 300)
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if not user or not password_hash.verify(payload.password, user.password_hash):
        raise api_error(401, "invalid_credentials", "Email or password is incorrect.")
    if user.is_suspended:
        raise api_error(403, "account_suspended", "This account is suspended. Contact support for assistance.")
    if not user.verified_at:
        raise api_error(403, "email_not_verified", "Verify your email before signing in.")
    create_session(db, response, user)
    return AuthResponse(user=serialize_user(user))


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    clear_session(db, request, response)
    response.status_code = 204
    return response


@router.get("/me")
def me(user: User | None = Depends(get_optional_user)) -> dict:
    return {"user": serialize_user(user) if user else None}
