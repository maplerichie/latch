from sqlalchemy import select

from app.database import SessionLocal
from app.models import CreditAccount, CreditLedger
from conftest import register_verified


def test_verified_signup_grants_450_credits_once(client):
    user = register_verified(client, "verified@example.com")
    assert user["verified"] is True
    credits = client.get("/api/credits")
    assert credits.status_code == 200
    assert credits.json()["balance"] == 450
    assert credits.json()["available"] == 450
    with SessionLocal() as db:
        grants = db.scalars(select(CreditLedger).where(CreditLedger.kind == "grant")).all()
        assert len(grants) == 1
        assert grants[0].operation == f"signup:{user['id']}"


def test_logout_and_login_restores_session(client):
    register_verified(client, "login@example.com")
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").json()["user"] is None
    wrong = client.post("/api/auth/login", json={"email": "login@example.com", "password": "wrong-password"})
    assert wrong.status_code == 401
    response = client.post("/api/auth/login", json={"email": "login@example.com", "password": "correct-horse-42"})
    assert response.status_code == 200
    assert client.get("/api/auth/me").json()["user"]["email"] == "login@example.com"


def test_unverified_registration_has_no_credit(client):
    response = client.post("/api/auth/register", json={"email": "pending@example.com", "password": "correct-horse-42"})
    assert response.status_code == 201
    with SessionLocal() as db:
        account = db.scalar(select(CreditAccount).join(CreditAccount.user).where(CreditAccount.user.has(email="pending@example.com")))
        assert account.balance == 0
