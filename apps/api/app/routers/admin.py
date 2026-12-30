from datetime import UTC, datetime, timedelta
from pathlib import Path
import shutil
from typing import Literal

import redis
from fastapi import APIRouter, Depends, Query
from rq import Queue, Worker
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import Session, aliased, joinedload

from app.config import get_settings
from app.database import get_db
from app.errors import api_error
from app.models import (
    AdminAuditLog,
    CreditAccount,
    CreditLedger,
    DownloadJob,
    MediaFile,
    SessionToken,
    User,
    new_id,
)
from app.schemas import (
    AccountActionRequest,
    AdminAccountActionOut,
    AdminAccountDetailOut,
    AdminAccountListOut,
    AdminAccountOut,
    AdminAdjustmentEntryOut,
    AdminAuditListOut,
    AdminAuditOut,
    AdminCreditAdjustmentOut,
    AdminJobActionOut,
    AdminJobListOut,
    AdminJobOut,
    AdminLedgerEntryOut,
    AdminOverviewOut,
    AdminStatsOut,
    BreakdownOut,
    CreditAdjustmentRequest,
    JobActionRequest,
    ServiceStatusOut,
    UsageDayOut,
)
from app.services.credits import get_account, grant_signup, release
from app.services.security import aware, get_admin_user
from app.services.storage import LocalStorage, S3Storage, get_storage

router = APIRouter(prefix="/admin", tags=["admin"])
ACTIVE_STATUSES = ("queued", "downloading", "processing", "uploading")
CANCELLABLE_STATUSES = ("queued", "downloading")
SUCCESS_STATUSES = ("ready", "expired")


def account_out(db: Session, user: User) -> AdminAccountOut:
    account = db.get(CreditAccount, user.id) or CreditAccount(balance=0, reserved=0)
    job_count = db.scalar(select(func.count()).select_from(DownloadJob).where(DownloadJob.user_id == user.id)) or 0
    credits_used = db.scalar(
        select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(
            CreditLedger.user_id == user.id,
            CreditLedger.kind == "capture",
        )
    ) or 0
    session_count = db.scalar(select(func.count()).select_from(SessionToken).where(SessionToken.user_id == user.id)) or 0
    last_job_at = db.scalar(select(func.max(DownloadJob.created_at)).where(DownloadJob.user_id == user.id))
    return AdminAccountOut(
        id=user.id,
        email=user.email,
        verified=bool(user.verified_at),
        is_superuser=user.is_superuser,
        is_suspended=user.is_suspended,
        created_at=user.created_at,
        balance=account.balance,
        reserved=account.reserved,
        available=account.balance - account.reserved,
        job_count=job_count,
        credits_used=credits_used,
        session_count=session_count,
        last_job_at=last_job_at,
    )


def job_out(job: DownloadJob) -> AdminJobOut:
    return AdminJobOut(
        id=job.id,
        user_id=job.user_id,
        user_email=job.user.email,
        title=job.title,
        canonical_url=job.canonical_url,
        platform=job.platform,
        mode=job.mode,
        quality=job.quality,
        quote=job.quote,
        status=job.status,
        progress=job.progress,
        error_code=job.error_code,
        created_at=job.created_at,
        updated_at=job.updated_at,
        size_bytes=job.media_file.size_bytes if job.media_file else 0,
    )


def audit_out(entry: AdminAuditLog) -> AdminAuditOut:
    return AdminAuditOut(
        id=entry.id,
        actor_email=entry.actor.email if entry.actor else None,
        target_email=entry.target.email if entry.target else None,
        action=entry.action,
        reason=entry.reason,
        details=entry.details or {},
        job_id=entry.job_id,
        created_at=entry.created_at,
    )


def record_audit(
    db: Session,
    admin: User,
    action: str,
    reason: str,
    *,
    target: User | None = None,
    job: DownloadJob | None = None,
    details: dict | None = None,
) -> None:
    db.add(
        AdminAuditLog(
            actor_user_id=admin.id,
            target_user_id=target.id if target else None,
            job_id=job.id if job else None,
            action=action,
            reason=reason,
            details=details or {},
        )
    )


def service(name: str, healthy: bool, detail: str, degraded: bool = False) -> ServiceStatusOut:
    return ServiceStatusOut(
        name=name,
        status="healthy" if healthy and not degraded else "degraded" if healthy else "unavailable",
        detail=detail,
    )


def breakdown(jobs: list[DownloadJob], attribute: str) -> list[BreakdownOut]:
    values: dict[str, BreakdownOut] = {}
    for job in jobs:
        label = getattr(job, attribute)
        item = values.setdefault(label, BreakdownOut(label=label, jobs=0, credits=0))
        item.jobs += 1
        if job.status in SUCCESS_STATUSES:
            item.credits += job.quote
    return sorted(values.values(), key=lambda item: (-item.jobs, item.label))


def get_target(db: Session, user_id: str, *, lock: bool = False) -> User:
    statement = select(User).where(User.id == user_id)
    if lock:
        statement = statement.with_for_update()
    user = db.scalar(statement)
    if not user:
        raise api_error(404, "account_not_found", "This account was not found.")
    return user


def lock_superusers(db: Session) -> None:
    db.scalars(select(User.id).where(User.is_superuser.is_(True)).order_by(User.id).with_for_update()).all()


def guard_last_superuser(db: Session, target: User) -> None:
    if not target.is_superuser or target.is_suspended:
        return
    active_admins = db.scalar(
        select(func.count()).select_from(User).where(User.is_superuser.is_(True), User.is_suspended.is_(False))
    ) or 0
    if active_admins <= 1:
        raise api_error(409, "last_superuser", "Promote another active superuser before removing this access.")


@router.get("/overview", response_model=AdminOverviewOut)
def overview(
    days: int = Query(default=7),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminOverviewOut:
    if days not in {7, 30, 90}:
        raise api_error(400, "invalid_period", "Choose a 7, 30, or 90 day period.")
    settings = get_settings()
    db.execute(text("SELECT 1"))
    now = datetime.now(UTC)
    today = now.date()
    start = today - timedelta(days=days - 1)
    start_at = datetime.combine(start, datetime.min.time(), UTC)
    jobs = db.scalars(select(DownloadJob).where(DownloadJob.created_at >= start_at)).all()
    succeeded = sum(job.status in SUCCESS_STATUSES for job in jobs)
    failed = sum(job.status == "failed" for job in jobs)
    cancelled = sum(job.status == "cancelled" for job in jobs)
    completed = succeeded + failed + cancelled
    oldest_queued = db.scalar(select(func.min(DownloadJob.created_at)).where(DownloadJob.status == "queued"))
    disk_scope = "storage" if settings.storage_backend == "local" else "scratch"
    disk_path = Path(settings.local_storage_path if disk_scope == "storage" else settings.worker_scratch_path)
    try:
        disk = shutil.disk_usage(disk_path)
        disk_total_bytes, disk_used_bytes, disk_free_bytes = disk.total, disk.used, disk.free
    except OSError:
        disk_total_bytes = disk_used_bytes = disk_free_bytes = None
    stats = AdminStatsOut(
        total_users=db.scalar(select(func.count()).select_from(User)) or 0,
        verified_users=db.scalar(select(func.count()).select_from(User).where(User.verified_at.is_not(None))) or 0,
        suspended_users=db.scalar(select(func.count()).select_from(User).where(User.is_suspended.is_(True))) or 0,
        total_jobs=db.scalar(select(func.count()).select_from(DownloadJob)) or 0,
        active_jobs=db.scalar(select(func.count()).select_from(DownloadJob).where(DownloadJob.status.in_(ACTIVE_STATUSES))) or 0,
        credits_granted=db.scalar(select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(CreditLedger.kind == "grant")) or 0,
        credits_used=db.scalar(select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(CreditLedger.kind == "capture")) or 0,
        stored_files=db.scalar(select(func.count()).select_from(MediaFile)) or 0,
        stored_bytes=db.scalar(select(func.coalesce(func.sum(MediaFile.size_bytes), 0))) or 0,
        disk_scope=disk_scope,
        disk_total_bytes=disk_total_bytes,
        disk_used_bytes=disk_used_bytes,
        disk_free_bytes=disk_free_bytes,
        queue_depth=0,
        worker_count=0,
        period_jobs=len(jobs),
        period_succeeded=succeeded,
        period_failed=failed,
        period_cancelled=cancelled,
        period_active_users=len({job.user_id for job in jobs}),
        period_credits_released=0,
        period_credits_adjusted=0,
        success_rate=round(succeeded / completed * 100, 1) if completed else 0,
        oldest_queued_seconds=max(0, int((now - aware(oldest_queued)).total_seconds())) if oldest_queued else 0,
    )
    buckets = {
        start + timedelta(days=offset): {"jobs": 0, "succeeded": 0, "failed": 0, "credits": 0, "released": 0}
        for offset in range(days)
    }
    for job in jobs:
        day = aware(job.created_at).date()
        if day not in buckets:
            continue
        buckets[day]["jobs"] += 1
        buckets[day]["succeeded"] += int(job.status in SUCCESS_STATUSES)
        buckets[day]["failed"] += int(job.status == "failed")
    ledger = db.execute(
        select(CreditLedger.created_at, CreditLedger.kind, CreditLedger.amount).where(CreditLedger.created_at >= start_at)
    ).all()
    for created_at, kind, amount in ledger:
        day = aware(created_at).date()
        if kind == "capture" and day in buckets:
            buckets[day]["credits"] += amount
        elif kind == "release" and day in buckets:
            buckets[day]["released"] += amount
            stats.period_credits_released += amount
        elif kind == "adjustment":
            stats.period_credits_adjusted += amount

    services = [service("API", True, "Accepting requests"), service("PostgreSQL", True, "Query succeeded")]
    try:
        connection = redis.Redis.from_url(settings.redis_url, socket_timeout=1, socket_connect_timeout=1)
        try:
            connection.ping()
            stats.queue_depth = Queue("downloads", connection=connection).count
            stats.worker_count = len(Worker.all(connection=connection))
        finally:
            connection.close()
        services.append(service("Redis queue", True, f"{stats.queue_depth} job{'s' if stats.queue_depth != 1 else ''} queued"))
        if settings.job_backend == "rq":
            services.append(service("Download workers", True, f"{stats.worker_count} connected", degraded=stats.worker_count == 0))
        else:
            services.append(service("Download workers", True, "Inline development processing"))
    except Exception:
        services.append(service("Redis queue", False, "Unavailable"))
        services.append(service("Download workers", False, "Queue status unknown"))
    try:
        storage = get_storage()
        if isinstance(storage, S3Storage):
            storage.client.head_bucket(Bucket=storage.bucket)
            services.append(service("Object storage", True, "Bucket reachable"))
        elif isinstance(storage, LocalStorage) and storage.root.is_dir():
            services.append(service("Object storage", True, "Local storage ready"))
        else:
            services.append(service("Object storage", False, "Unavailable"))
    except Exception:
        services.append(service("Object storage", False, "Unavailable"))

    recent_failures = db.scalars(
        select(DownloadJob)
        .options(joinedload(DownloadJob.user), joinedload(DownloadJob.media_file))
        .where(DownloadJob.status == "failed")
        .order_by(DownloadJob.created_at.desc())
        .limit(6)
    ).all()
    recent_activity = db.scalars(
        select(AdminAuditLog)
        .options(joinedload(AdminAuditLog.actor), joinedload(AdminAuditLog.target))
        .order_by(AdminAuditLog.created_at.desc())
        .limit(6)
    ).all()
    return AdminOverviewOut(
        days=days,
        stats=stats,
        usage=[UsageDayOut(date=day.isoformat(), **values) for day, values in buckets.items()],
        services=services,
        platforms=breakdown(jobs, "platform"),
        modes=breakdown(jobs, "mode"),
        statuses=breakdown(jobs, "status"),
        recent_failures=[job_out(job) for job in recent_failures],
        recent_activity=[audit_out(entry) for entry in recent_activity],
    )


@router.get("/accounts", response_model=AdminAccountListOut)
def accounts(
    query: str = Query(default="", max_length=320),
    state: Literal["all", "active", "suspended"] = "all",
    verification: Literal["all", "verified", "pending"] = "all",
    role: Literal["all", "user", "superuser"] = "all",
    sort: Literal["created_desc", "email_asc", "available_desc"] = "created_desc",
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminAccountListOut:
    filters = []
    if query.strip():
        filters.append(User.email.contains(query.strip().lower()))
    if state != "all":
        filters.append(User.is_suspended.is_(state == "suspended"))
    if verification != "all":
        filters.append(User.verified_at.is_not(None) if verification == "verified" else User.verified_at.is_(None))
    if role != "all":
        filters.append(User.is_superuser.is_(role == "superuser"))
    total = db.scalar(select(func.count()).select_from(User).where(*filters)) or 0
    order = User.created_at.desc()
    if sort == "email_asc":
        order = User.email.asc()
    elif sort == "available_desc":
        order = (func.coalesce(CreditAccount.balance, 0) - func.coalesce(CreditAccount.reserved, 0)).desc()
    users = db.scalars(
        select(User)
        .outerjoin(CreditAccount)
        .where(*filters)
        .order_by(order)
        .limit(limit)
        .offset(offset)
    ).all()
    return AdminAccountListOut(total=total, limit=limit, offset=offset, accounts=[account_out(db, user) for user in users])


@router.get("/accounts/{user_id}", response_model=AdminAccountDetailOut)
def account_detail(
    user_id: str,
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminAccountDetailOut:
    user = get_target(db, user_id)
    jobs = db.scalars(
        select(DownloadJob)
        .options(joinedload(DownloadJob.user), joinedload(DownloadJob.media_file))
        .where(DownloadJob.user_id == user.id)
        .order_by(DownloadJob.created_at.desc())
        .limit(20)
    ).all()
    entries = db.scalars(
        select(CreditLedger).where(CreditLedger.user_id == user.id).order_by(CreditLedger.created_at.desc()).limit(30)
    ).all()
    activity = db.scalars(
        select(AdminAuditLog)
        .options(joinedload(AdminAuditLog.actor), joinedload(AdminAuditLog.target))
        .where(AdminAuditLog.target_user_id == user.id)
        .order_by(AdminAuditLog.created_at.desc())
        .limit(20)
    ).all()
    return AdminAccountDetailOut(
        account=account_out(db, user),
        jobs=[job_out(job) for job in jobs],
        entries=[AdminLedgerEntryOut.model_validate(entry) for entry in entries],
        activity=[audit_out(entry) for entry in activity],
    )


@router.post("/accounts/{user_id}/credits", response_model=AdminCreditAdjustmentOut)
def adjust_credits(
    user_id: str,
    payload: CreditAdjustmentRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminCreditAdjustmentOut:
    reason = payload.reason.strip()
    if payload.amount == 0:
        raise api_error(400, "invalid_adjustment", "Enter a non-zero credit adjustment.")
    if len(reason) < 3:
        raise api_error(400, "invalid_adjustment", "Add a short reason for this adjustment.")
    user = get_target(db, user_id)
    account = get_account(db, user.id, lock=True)
    previous = account.balance
    if account.balance + payload.amount - account.reserved < 0:
        raise api_error(409, "insufficient_account_balance", "This deduction would exceed the account's available credits.")
    account.balance += payload.amount
    entry = CreditLedger(
        user_id=user.id,
        operation=f"admin:{new_id()}",
        kind="adjustment",
        amount=payload.amount,
        note=f"{reason} (by {admin.email})",
    )
    db.add(entry)
    record_audit(db, admin, "credits_adjusted", reason, target=user, details={"amount": payload.amount, "previous_balance": previous, "new_balance": account.balance})
    db.commit()
    return AdminCreditAdjustmentOut(
        account=account_out(db, user),
        entry=AdminAdjustmentEntryOut(kind=entry.kind, amount=entry.amount, note=reason, created_at=entry.created_at),
    )


@router.post("/accounts/{user_id}/actions", response_model=AdminAccountActionOut)
def account_action(
    user_id: str,
    payload: AccountActionRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminAccountActionOut:
    action = payload.action
    if action in {"suspend", "demote"}:
        lock_superusers(db)
    user = get_target(db, user_id, lock=True)
    reason = payload.reason.strip()
    if user.id == admin.id and action in {"suspend", "demote"}:
        raise api_error(409, "unsafe_self_action", "Use another superuser to suspend or demote this account.")
    details: dict = {}
    message = ""
    if action == "suspend":
        if user.is_suspended:
            raise api_error(409, "already_suspended", "This account is already suspended.")
        guard_last_superuser(db, user)
        user.is_suspended = True
        revoked = db.execute(delete(SessionToken).where(SessionToken.user_id == user.id)).rowcount
        cancelled = 0
        active_jobs = db.scalars(select(DownloadJob).where(DownloadJob.user_id == user.id, DownloadJob.status.in_(CANCELLABLE_STATUSES)).with_for_update()).all()
        for job in active_jobs:
            job.status = "cancelled"
            job.error_code = "account_suspended"
            release(db, job)
            cancelled += 1
        details = {"sessions_revoked": revoked, "jobs_cancelled": cancelled}
        message = f"Suspended {user.email}."
    elif action == "reactivate":
        if not user.is_suspended:
            raise api_error(409, "not_suspended", "This account is not suspended.")
        user.is_suspended = False
        message = f"Reactivated {user.email}."
    elif action == "verify":
        if user.verified_at:
            raise api_error(409, "already_verified", "This account is already verified.")
        user.verified_at = datetime.now(UTC)
        grant_signup(db, user, get_settings().signup_credits)
        details = {"signup_credits": get_settings().signup_credits}
        message = f"Verified {user.email}."
    elif action == "promote":
        if user.is_superuser:
            raise api_error(409, "already_superuser", "This account is already a superuser.")
        if user.is_suspended:
            raise api_error(409, "account_suspended", "Reactivate this account before promoting it.")
        if not user.verified_at:
            raise api_error(409, "verification_required", "Verify this account before promoting it.")
        user.is_superuser = True
        message = f"Promoted {user.email} to superuser."
    elif action == "demote":
        if not user.is_superuser:
            raise api_error(409, "not_superuser", "This account is not a superuser.")
        guard_last_superuser(db, user)
        user.is_superuser = False
        message = f"Removed superuser access from {user.email}."
    elif action == "revoke_sessions":
        revoked = db.execute(delete(SessionToken).where(SessionToken.user_id == user.id)).rowcount
        details = {"sessions_revoked": revoked}
        message = f"Revoked {revoked} session{'s' if revoked != 1 else ''} for {user.email}."
    record_audit(db, admin, f"account_{action}", reason, target=user, details=details)
    db.commit()
    return AdminAccountActionOut(message=message, account=account_out(db, user))


@router.get("/jobs", response_model=AdminJobListOut)
def jobs(
    query: str = Query(default="", max_length=320),
    status: str = Query(default="all", max_length=24),
    platform: str = Query(default="all", max_length=32),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminJobListOut:
    filters = []
    if query.strip():
        value = query.strip().lower()
        filters.append(or_(
            func.lower(User.email).contains(value),
            func.lower(DownloadJob.title).contains(value),
            func.lower(DownloadJob.canonical_url).contains(value),
            func.lower(DownloadJob.id).contains(value),
        ))
    if status != "all":
        filters.append(DownloadJob.status == status)
    if platform != "all":
        filters.append(DownloadJob.platform == platform)
    total = db.scalar(select(func.count()).select_from(DownloadJob).join(User).where(*filters)) or 0
    records = db.scalars(
        select(DownloadJob)
        .join(User)
        .options(joinedload(DownloadJob.user), joinedload(DownloadJob.media_file))
        .where(*filters)
        .order_by(DownloadJob.created_at.desc(), DownloadJob.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return AdminJobListOut(total=total, limit=limit, offset=offset, jobs=[job_out(job) for job in records])


@router.post("/jobs/{job_id}/cancel", response_model=AdminJobActionOut)
def cancel_job(
    job_id: str,
    payload: JobActionRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminJobActionOut:
    job = db.scalar(
        select(DownloadJob)
        .options(joinedload(DownloadJob.user), joinedload(DownloadJob.media_file))
        .where(DownloadJob.id == job_id)
        .with_for_update()
    )
    if not job:
        raise api_error(404, "job_not_found", "This job was not found.")
    if job.status not in CANCELLABLE_STATUSES:
        raise api_error(409, "cannot_cancel", "Only queued or downloading jobs can be cancelled.")
    job.status = "cancelled"
    job.error_code = "cancelled_by_admin"
    refunded = release(db, job)
    reason = payload.reason.strip()
    record_audit(db, admin, "job_cancelled", reason, target=job.user, job=job, details={"refunded": refunded})
    db.commit()
    return AdminJobActionOut(message=f"Cancelled the job and refunded {refunded} credits.", job=job_out(job))


@router.get("/audit", response_model=AdminAuditListOut)
def audit_log(
    query: str = Query(default="", max_length=320),
    action: str = Query(default="all", max_length=64),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> AdminAuditListOut:
    actor = aliased(User)
    target = aliased(User)
    filters = []
    if action != "all":
        filters.append(AdminAuditLog.action == action)
    if query.strip():
        value = query.strip().lower()
        filters.append(or_(actor.email.contains(value), target.email.contains(value), AdminAuditLog.reason.contains(value)))
    total = db.scalar(
        select(func.count()).select_from(AdminAuditLog)
        .outerjoin(actor, AdminAuditLog.actor_user_id == actor.id)
        .outerjoin(target, AdminAuditLog.target_user_id == target.id)
        .where(*filters)
    ) or 0
    entries = db.scalars(
        select(AdminAuditLog)
        .outerjoin(actor, AdminAuditLog.actor_user_id == actor.id)
        .outerjoin(target, AdminAuditLog.target_user_id == target.id)
        .options(joinedload(AdminAuditLog.actor), joinedload(AdminAuditLog.target))
        .where(*filters)
        .order_by(AdminAuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return AdminAuditListOut(total=total, limit=limit, offset=offset, entries=[audit_out(entry) for entry in entries])
