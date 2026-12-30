from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    verified: bool
    is_superuser: bool
    is_suspended: bool


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    captcha_token: str | None = None


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    user: UserOut
    verification_required: bool = False
    dev_verification_token: str | None = None


class VerifyRequest(BaseModel):
    token: str


class InspectRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class InspectionOut(BaseModel):
    id: str
    canonical_url: str
    platform: str
    engine: str
    media_type: str
    title: str
    caption: str
    thumbnail: str | None
    duration_seconds: float | None
    options: dict
    assets: list[dict]


class JobCreate(BaseModel):
    inspection_id: str
    mode: Literal["video", "audio", "images"]
    quality: Literal["full_hd", "highest"] = "full_hd"
    asset_ids: list[str] = Field(default_factory=list, max_length=50)
    idempotency_key: str = Field(min_length=8, max_length=128)


class MediaFileOut(BaseModel):
    filename: str
    content_type: str
    size_bytes: int
    expires_at: datetime


class JobOut(BaseModel):
    id: str
    inspection_id: str
    title: str
    platform: str
    mode: str
    quality: str
    quote: int
    status: str
    progress: float
    error_code: str | None
    created_at: datetime
    file: MediaFileOut | None = None


class CreditEntryOut(BaseModel):
    kind: str
    amount: int
    job_id: str | None
    created_at: datetime


class CreditOut(BaseModel):
    balance: int
    reserved: int
    available: int
    entries: list[CreditEntryOut]

class ServiceStatusOut(BaseModel):
    name: str
    status: Literal["healthy", "degraded", "unavailable"]
    detail: str


class UsageDayOut(BaseModel):
    date: str
    jobs: int
    succeeded: int
    failed: int
    credits: int
    released: int


class BreakdownOut(BaseModel):
    label: str
    jobs: int
    credits: int


class AdminJobOut(BaseModel):
    id: str
    user_id: str
    user_email: str
    title: str
    canonical_url: str
    platform: str
    mode: str
    quality: str
    quote: int
    status: str
    progress: float
    error_code: str | None
    created_at: datetime
    updated_at: datetime
    size_bytes: int


class AdminAuditOut(BaseModel):
    id: str
    actor_email: str | None
    target_email: str | None
    action: str
    reason: str
    details: dict
    job_id: str | None
    created_at: datetime


class AdminStatsOut(BaseModel):
    total_users: int
    verified_users: int
    suspended_users: int
    total_jobs: int
    active_jobs: int
    credits_granted: int
    credits_used: int
    stored_files: int
    stored_bytes: int
    disk_scope: Literal["storage", "scratch"]
    disk_total_bytes: int | None
    disk_used_bytes: int | None
    disk_free_bytes: int | None
    queue_depth: int
    worker_count: int
    period_jobs: int
    period_succeeded: int
    period_failed: int
    period_cancelled: int
    period_active_users: int
    period_credits_released: int
    period_credits_adjusted: int
    success_rate: float
    oldest_queued_seconds: int


class AdminOverviewOut(BaseModel):
    days: int
    stats: AdminStatsOut
    usage: list[UsageDayOut]
    services: list[ServiceStatusOut]
    platforms: list[BreakdownOut]
    modes: list[BreakdownOut]
    statuses: list[BreakdownOut]
    recent_failures: list[AdminJobOut]
    recent_activity: list[AdminAuditOut]


class AdminAccountOut(BaseModel):
    id: str
    email: str
    verified: bool
    is_superuser: bool
    is_suspended: bool
    created_at: datetime
    balance: int
    reserved: int
    available: int
    job_count: int
    credits_used: int
    session_count: int
    last_job_at: datetime | None


class AdminAccountListOut(BaseModel):
    total: int
    limit: int
    offset: int
    accounts: list[AdminAccountOut]


class CreditAdjustmentRequest(BaseModel):
    amount: int = Field(ge=-100_000, le=100_000)
    reason: str = Field(min_length=3, max_length=200)


class AdminAdjustmentEntryOut(BaseModel):
    kind: str
    amount: int
    note: str
    created_at: datetime


class AdminCreditAdjustmentOut(BaseModel):
    account: AdminAccountOut
    entry: AdminAdjustmentEntryOut


class AdminLedgerEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: str
    amount: int
    job_id: str | None
    note: str | None
    created_at: datetime


class AdminAccountDetailOut(BaseModel):
    account: AdminAccountOut
    jobs: list[AdminJobOut]
    entries: list[AdminLedgerEntryOut]
    activity: list[AdminAuditOut]


class AccountActionRequest(BaseModel):
    action: Literal["suspend", "reactivate", "verify", "promote", "demote", "revoke_sessions"]
    reason: str = Field(min_length=3, max_length=200)


class AdminAccountActionOut(BaseModel):
    message: str
    account: AdminAccountOut


class AdminJobListOut(BaseModel):
    total: int
    limit: int
    offset: int
    jobs: list[AdminJobOut]


class AdminJobActionOut(BaseModel):
    message: str
    job: AdminJobOut


class JobActionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


class AdminAuditListOut(BaseModel):
    total: int
    limit: int
    offset: int
    entries: list[AdminAuditOut]
