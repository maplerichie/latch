import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import altcha
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import api_error
from app.models import CaptchaSolution


def create_altcha_challenge() -> dict:
    settings = get_settings()
    challenge = altcha.create_challenge(
        algorithm="PBKDF2/SHA-256",
        cost=settings.altcha_cost,
        counter=secrets.randbelow(settings.altcha_cost) + settings.altcha_cost,
        expires_at=datetime.now(UTC) + timedelta(seconds=settings.altcha_challenge_ttl_seconds),
        hmac_secret=settings.altcha_hmac_key,
        hmac_key_secret=settings.altcha_key_secret,
    )
    return challenge.to_dict()


def accept_altcha_solution(db: Session, payload: str) -> None:
    settings = get_settings()
    try:
        result = altcha.verify_solution(
            payload,
            settings.altcha_hmac_key,
            hmac_key_secret=settings.altcha_key_secret,
        )
    except (TypeError, ValueError):
        result = None
    if not result or not result.verified:
        raise api_error(400, "captcha_failed", "Signup verification failed. Try again.")

    payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    if db.get(CaptchaSolution, payload_hash):
        raise api_error(400, "captcha_failed", "Signup verification expired. Try again.")
    db.add(
        CaptchaSolution(
            payload_hash=payload_hash,
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.altcha_challenge_ttl_seconds),
        )
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise api_error(400, "captcha_failed", "Signup verification expired. Try again.") from None
