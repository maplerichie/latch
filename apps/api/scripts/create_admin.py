import argparse
import getpass
import os
from datetime import UTC, datetime

from pwdlib import PasswordHash
from sqlalchemy import select

from app.database import SessionLocal
from app.models import User
from app.services.credits import get_account, grant_signup
from app.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote a verified Latch administrator.")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Administrator password: ")
    if len(password) < 8 or len(password) > 128:
        raise SystemExit("Password must contain between 8 and 128 characters.")
    email = args.email.strip().lower()
    if "@" not in email:
        raise SystemExit("Enter a valid email address.")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if not user:
            user = User(email=email, password_hash="")
            db.add(user)
            db.flush()
        user.password_hash = PasswordHash.recommended().hash(password)
        user.verified_at = user.verified_at or datetime.now(UTC)
        user.is_superuser = True
        get_account(db, user.id)
        grant_signup(db, user, get_settings().signup_credits)
        db.commit()
    print(f"Administrator ready: {email}")


if __name__ == "__main__":
    main()
