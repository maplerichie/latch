from sqlalchemy import select

from app.database import SessionLocal
from app.models import CreditLedger, User
from conftest import inspect_video, register_verified


def make_admin(client, email="admin@example.com"):
    admin = register_verified(client, email)
    with SessionLocal() as db:
        user = db.get(User, admin["id"])
        user.is_superuser = True
        db.commit()
    return admin


def test_admin_endpoints_require_a_superuser(client):
    assert client.get("/api/admin/overview").status_code == 401
    register_verified(client)
    response = client.get("/api/admin/overview")
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "admin_required"
    make_admin(client)
    assert client.get("/api/admin/overview").status_code == 200
    assert client.get("/api/auth/me").json()["user"]["is_superuser"] is True


def test_admin_overview_reports_usage_accounts_and_services(client):
    member = register_verified(client, "member@example.com")
    inspection = inspect_video(client)
    created = client.post("/api/jobs", json={
        "inspection_id": inspection["id"],
        "mode": "video",
        "quality": "full_hd",
        "asset_ids": [],
        "idempotency_key": "admin-usage-job",
    })
    assert created.status_code == 201
    make_admin(client)

    overview = client.get("/api/admin/overview")
    assert overview.status_code == 200
    data = overview.json()
    assert data["stats"]["total_users"] == 2
    assert data["stats"]["verified_users"] == 2
    assert data["stats"]["total_jobs"] == 1
    assert data["stats"]["credits_used"] == 6
    assert data["stats"]["disk_scope"] == "storage"
    assert data["stats"]["disk_free_bytes"] > 0
    assert data["stats"]["disk_used_bytes"] + data["stats"]["disk_free_bytes"] == data["stats"]["disk_total_bytes"]
    assert sum(day["jobs"] for day in data["usage"]) == 1
    assert sum(day["credits"] for day in data["usage"]) == 6
    assert {item["name"] for item in data["services"]} == {
        "API", "PostgreSQL", "Redis queue", "Download workers", "Object storage"
    }

    accounts = client.get("/api/admin/accounts", params={"query": "member@"})
    assert accounts.status_code == 200
    assert accounts.json()["total"] == 1
    account = accounts.json()["accounts"][0]
    assert account["id"] == member["id"]
    assert account["job_count"] == 1
    assert account["credits_used"] == 6


def test_admin_credit_adjustments_are_audited_and_bounded(client):
    member = register_verified(client, "credits@example.com")
    make_admin(client)
    response = client.post(f"/api/admin/accounts/{member['id']}/credits", json={
        "amount": 25,
        "reason": "Support adjustment",
    })
    assert response.status_code == 200
    assert response.json()["account"]["balance"] == 475
    assert response.json()["entry"]["amount"] == 25
    with SessionLocal() as db:
        entry = db.scalar(select(CreditLedger).where(CreditLedger.kind == "adjustment"))
        assert entry.note == "Support adjustment (by admin@example.com)"

    rejected = client.post(f"/api/admin/accounts/{member['id']}/credits", json={
        "amount": -476,
        "reason": "Excessive deduction",
    })
    assert rejected.status_code == 409
    accounts = client.get("/api/admin/accounts", params={"query": "credits@"})
    assert accounts.json()["accounts"][0]["balance"] == 475
    zero = client.post(f"/api/admin/accounts/{member['id']}/credits", json={"amount": 0, "reason": "No change"})
    assert zero.status_code == 400


def test_suspension_revokes_access_and_reactivation_restores_login(client):
    member = register_verified(client, "suspend@example.com")
    make_admin(client)
    response = client.post(f"/api/admin/accounts/{member['id']}/actions", json={
        "action": "suspend", "reason": "Abuse investigation",
    })
    assert response.status_code == 200
    assert response.json()["account"]["is_suspended"] is True
    assert response.json()["account"]["session_count"] == 0

    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as member_client:
        rejected = member_client.post("/api/auth/login", json={"email": "suspend@example.com", "password": "correct-horse-42"})
        assert rejected.status_code == 403
        assert rejected.json()["detail"]["code"] == "account_suspended"
        restored = client.post(f"/api/admin/accounts/{member['id']}/actions", json={
            "action": "reactivate", "reason": "Review completed",
        })
        assert restored.status_code == 200
        assert member_client.post("/api/auth/login", json={"email": "suspend@example.com", "password": "correct-horse-42"}).status_code == 200
        assert member_client.get("/api/auth/me").json()["user"]["is_suspended"] is False
        revoked = client.post(f"/api/admin/accounts/{member['id']}/actions", json={
            "action": "revoke_sessions", "reason": "Security review",
        })
        assert revoked.status_code == 200
        assert member_client.get("/api/auth/me").json()["user"] is None


def test_account_role_guards_verification_and_audit_history(client):
    admin = make_admin(client)
    self_action = client.post(f"/api/admin/accounts/{admin['id']}/actions", json={
        "action": "demote", "reason": "Unsafe self demotion",
    })
    assert self_action.status_code == 409
    assert self_action.json()["detail"]["code"] == "unsafe_self_action"

    member = register_verified(client, "roles@example.com")
    make_admin(client, "owner@example.com")
    promoted = client.post(f"/api/admin/accounts/{member['id']}/actions", json={
        "action": "promote", "reason": "Operations delegation",
    })
    assert promoted.status_code == 200
    assert promoted.json()["account"]["is_superuser"] is True
    demoted = client.post(f"/api/admin/accounts/{member['id']}/actions", json={
        "action": "demote", "reason": "Access review",
    })
    assert demoted.status_code == 200
    assert demoted.json()["account"]["is_superuser"] is False

    audit = client.get("/api/admin/audit", params={"query": "roles@example.com"})
    assert audit.status_code == 200
    assert {entry["action"] for entry in audit.json()["entries"]} == {"account_promote", "account_demote"}
    assert all(entry["actor_email"] == "owner@example.com" for entry in audit.json()["entries"])


def test_manual_verification_grants_signup_once(client):
    pending = client.post("/api/auth/register", json={"email": "pending-admin@example.com", "password": "correct-horse-42"}).json()["user"]
    make_admin(client)
    response = client.post(f"/api/admin/accounts/{pending['id']}/actions", json={
        "action": "verify", "reason": "Verified offline",
    })
    assert response.status_code == 200
    assert response.json()["account"]["verified"] is True
    assert response.json()["account"]["balance"] == 450
    detail = client.get(f"/api/admin/accounts/{pending['id']}")
    assert detail.status_code == 200
    assert detail.json()["activity"][0]["action"] == "account_verify"


def test_admin_cancellation_refunds_and_records_job_audit(client, monkeypatch):
    from app.routers import jobs as job_router
    monkeypatch.setattr(job_router, "dispatch_job", lambda _job_id: None)
    member = register_verified(client, "job-cancel@example.com")
    inspection = inspect_video(client)
    created = client.post("/api/jobs", json={
        "inspection_id": inspection["id"],
        "mode": "video",
        "quality": "full_hd",
        "asset_ids": [],
        "idempotency_key": "admin-cancel-job",
    })
    assert created.status_code == 201
    assert created.json()["status"] == "queued"
    make_admin(client)
    cancelled = client.post(f"/api/admin/jobs/{created.json()['id']}/cancel", json={"reason": "Source review"})
    assert cancelled.status_code == 200
    assert cancelled.json()["job"]["status"] == "cancelled"
    accounts = client.get("/api/admin/accounts", params={"query": "job-cancel@example.com"})
    assert accounts.json()["accounts"][0]["available"] == 450
    audit = client.get("/api/admin/audit", params={"action": "job_cancelled"})
    assert audit.json()["entries"][0]["details"] == {"refunded": 6}


def test_completed_jobs_cannot_be_cancelled_or_reported_as_refunded(client):
    member = register_verified(client, "completed-cancel@example.com")
    inspection = inspect_video(client)
    created = client.post("/api/jobs", json={
        "inspection_id": inspection["id"],
        "mode": "video",
        "quality": "full_hd",
        "asset_ids": [],
        "idempotency_key": "completed-cancel-job",
    })
    assert created.status_code == 201
    assert client.get(f"/api/jobs/{created.json()['id']}").json()["status"] == "ready"
    make_admin(client)

    response = client.post(f"/api/admin/jobs/{created.json()['id']}/cancel", json={"reason": "Too late"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "cannot_cancel"
    account = client.get("/api/admin/accounts", params={"query": "completed-cancel@example.com"}).json()["accounts"][0]
    assert account["balance"] == 444
    assert client.get("/api/admin/audit", params={"action": "job_cancelled"}).json()["total"] == 0


def test_admin_job_search_includes_source_url_and_job_id(client):
    register_verified(client, "job-search@example.com")
    inspection = inspect_video(client)
    created = client.post("/api/jobs", json={
        "inspection_id": inspection["id"],
        "mode": "video",
        "quality": "full_hd",
        "asset_ids": [],
        "idempotency_key": "admin-search-job",
    })
    assert created.status_code == 201
    job_id = created.json()["id"]
    make_admin(client)

    for query in ("youtube.com/watch", job_id[:8], job_id):
        response = client.get("/api/admin/jobs", params={"query": query})
        assert response.status_code == 200
        assert response.json()["total"] == 1
        job = response.json()["jobs"][0]
        assert job["id"] == job_id
        assert job["canonical_url"] == inspection["canonical_url"]

def test_account_filters_and_period_validation(client):
    member = register_verified(client, "filter@example.com")
    make_admin(client)
    suspended = client.post(f"/api/admin/accounts/{member['id']}/actions", json={"action": "suspend", "reason": "Filter validation"})
    assert suspended.status_code == 200
    filtered = client.get("/api/admin/accounts", params={"state": "suspended", "verification": "verified", "sort": "email_asc"})
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["accounts"][0]["email"] == "filter@example.com"
    assert filtered.json()["limit"] == 25
    assert client.get("/api/admin/overview", params={"days": 14}).status_code == 400
    overview = client.get("/api/admin/overview", params={"days": 30})
    assert len(overview.json()["usage"]) == 30
