import json
from datetime import UTC, datetime

import redis
from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import FileResponse, RedirectResponse
from rq import Queue
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import SessionLocal, get_db
from app.errors import api_error
from app.models import CreditAccount, CreditLedger, DownloadJob, Inspection, MediaFile, User
from app.schemas import CreditEntryOut, CreditOut, JobCreate, JobOut, MediaFileOut
from app.services.capacity import CapacityUnavailable, ensure_job_admission
from app.services.credits import capture, release, reserve
from app.services.pricing import images_quote, validate_transfer
from app.services.rate_limit import rate_limit
from app.services.security import aware, get_current_user, get_verified_user
from app.services.storage import LocalStorage, get_storage

router = APIRouter(tags=["jobs"])


def file_out(media: MediaFile | None) -> MediaFileOut | None:
    if not media:
        return None
    return MediaFileOut(
        filename=media.filename,
        content_type=media.content_type,
        size_bytes=media.size_bytes,
        expires_at=media.expires_at,
    )


def serialize_job(job: DownloadJob) -> JobOut:
    return JobOut(
        id=job.id,
        inspection_id=job.inspection_id,
        title=job.title,
        platform=job.platform,
        mode=job.mode,
        quality=job.quality,
        quote=job.quote,
        status=job.status,
        progress=job.progress,
        error_code=job.error_code,
        created_at=job.created_at,
        file=file_out(job.media_file),
    )


def get_owned_job(db: Session, job_id: str, user: User) -> DownloadJob:
    job = db.scalar(
        select(DownloadJob)
        .options(joinedload(DownloadJob.media_file))
        .where(DownloadJob.id == job_id, DownloadJob.user_id == user.id)
    )
    if not job:
        raise api_error(404, "job_not_found", "This download was not found.")
    return job


def dispatch_job(job_id: str) -> None:
    settings = get_settings()
    try:
        if settings.job_backend == "rq":
            connection = redis.Redis.from_url(settings.redis_url)
            Queue("downloads", connection=connection).enqueue(
                "worker.process_job",
                job_id,
                job_timeout=settings.worker_timeout_seconds,
            )
        else:
            from worker import process_job

            process_job(job_id)
    except Exception:
        db = SessionLocal()
        try:
            job = db.get(DownloadJob, job_id)
            if job and job.status == "queued":
                job.status = "failed"
                job.error_code = "queue_unavailable"
                release(db, job)
                db.commit()
        finally:
            db.close()


def select_job_configuration(inspection: Inspection, payload: JobCreate) -> tuple[str, list[str], int, int, float | None]:
    assets = inspection.assets or []
    selected: list[dict] = []
    if payload.asset_ids:
        by_id = {str(asset["id"]): asset for asset in assets}
        if any(asset_id not in by_id for asset_id in payload.asset_ids):
            raise api_error(400, "invalid_asset_selection", "The selected media items are invalid.")
        selected = [by_id[asset_id] for asset_id in dict.fromkeys(payload.asset_ids)]

    if payload.mode == "images":
        images = [asset for asset in assets if asset.get("kind") == "image"]
        selected = selected or images
        if any(asset.get("kind") != "image" for asset in selected):
            raise api_error(400, "invalid_asset_selection", "Only image items can use image mode.")
        size = sum(int(asset.get("size_bytes") or 0) for asset in selected)
        return "gallery-dl", [str(asset["id"]) for asset in selected], images_quote(len(selected), size), size, None

    options = inspection.options
    if inspection.media_type == "playlist":
        selected = selected or [asset for asset in assets if asset.get("kind") == "video"]
        if not selected or any(asset.get("kind") != "video" or not asset.get("options") for asset in selected):
            raise api_error(400, "invalid_asset_selection", "Select at least one playlist video.")
        quality = "highest" if payload.mode == "audio" else payload.quality
        choices = [asset["options"].get(payload.mode, {}).get(quality) for asset in selected]
        if any(choice is None for choice in choices):
            raise api_error(400, "mode_unavailable", "That format is not available for every selected item.")
        quote = sum(int(choice["quote"]) for choice in choices if choice)
        estimated_bytes = sum(int(choice["estimated_bytes"]) for choice in choices if choice)
        duration_seconds = sum(float(asset["options"].get("duration_seconds") or 0) for asset in selected) or None
        validate_transfer(duration_seconds or 0, estimated_bytes)
        return "yt-dlp", [str(asset["id"]) for asset in selected], quote, estimated_bytes, duration_seconds
    if selected:
        if len(selected) != 1 or selected[0].get("kind") != "video" or not selected[0].get("options"):
            raise api_error(400, "invalid_asset_selection", "Select one video item for video or audio mode.")
        options = selected[0]["options"]
    quality = "highest" if payload.mode == "audio" else payload.quality
    option = options.get(payload.mode, {}).get(quality)
    if not option:
        raise api_error(400, "mode_unavailable", "That format is not available for this media.")
    duration = float(options.get("duration_seconds") or inspection.duration_seconds or 0) or None
    return "yt-dlp", [str(asset["id"]) for asset in selected], int(option["quote"]), int(option["estimated_bytes"]), duration


@router.post("/jobs", response_model=JobOut, status_code=201)
def create_job(
    payload: JobCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
) -> JobOut:
    rate_limit(request, f"jobs:{user.id}", 20, 600)
    existing = db.scalar(
        select(DownloadJob)
        .options(joinedload(DownloadJob.media_file))
        .where(DownloadJob.user_id == user.id, DownloadJob.idempotency_key == payload.idempotency_key)
    )
    if existing:
        return serialize_job(existing)
    inspection = db.get(Inspection, payload.inspection_id)
    if not inspection or aware(inspection.expires_at) <= datetime.now(UTC):
        raise api_error(410, "inspection_expired", "Inspect the link again before downloading.")
    engine, selection, quote, estimated_bytes, duration_seconds = select_job_configuration(inspection, payload)
    try:
        ensure_job_admission(db, estimated_bytes, duration_seconds)
    except CapacityUnavailable:
        raise api_error(503, "capacity_unavailable", "Download capacity is full. Try again shortly.")
    quality = "highest" if payload.mode == "audio" else payload.quality
    job = DownloadJob(
        user_id=user.id,
        inspection_id=inspection.id,
        canonical_url=inspection.canonical_url,
        platform=inspection.platform,
        engine=engine,
        title=inspection.title,
        mode=payload.mode,
        quality=quality,
        asset_selection=selection,
        quote=quote,
        estimated_bytes=estimated_bytes,
        duration_seconds=duration_seconds,
        idempotency_key=payload.idempotency_key,
    )
    try:
        db.add(job)
        db.flush()
        reserve(db, user, job, quote)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(DownloadJob)
            .options(joinedload(DownloadJob.media_file))
            .where(DownloadJob.user_id == user.id, DownloadJob.idempotency_key == payload.idempotency_key)
        )
        if existing:
            return serialize_job(existing)
        raise
    except Exception:
        db.rollback()
        raise
    background_tasks.add_task(dispatch_job, job.id)
    job.media_file = None
    return serialize_job(job)


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[JobOut]:
    jobs = db.scalars(
        select(DownloadJob)
        .options(joinedload(DownloadJob.media_file))
        .where(DownloadJob.user_id == user.id)
        .order_by(desc(DownloadJob.created_at))
        .limit(30)
    ).unique()
    return [serialize_job(job) for job in jobs]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> JobOut:
    return serialize_job(get_owned_job(db, job_id, user))


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: str, user: User = Depends(get_verified_user), db: Session = Depends(get_db)) -> JobOut:
    job = get_owned_job(db, job_id, user)
    if job.status not in {"queued", "downloading"}:
        raise api_error(409, "cannot_cancel", "This download can no longer be cancelled.")
    job.status = "cancelled"
    job.error_code = "cancelled_by_user"
    release(db, job)
    db.commit()
    return serialize_job(job)


@router.get("/jobs/{job_id}/download")
def download_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = get_owned_job(db, job_id, user)
    media = job.media_file
    if job.status != "ready" or not media or aware(media.expires_at) <= datetime.now(UTC):
        raise api_error(410, "file_expired", "This file is no longer available. Inspect the link again.")
    storage = get_storage()
    if isinstance(storage, LocalStorage):
        path = storage.path_for(media.object_key)
        if not path.is_file():
            raise api_error(410, "file_expired", "This file is no longer available.")
        return FileResponse(path, media_type=media.content_type, filename=media.filename)
    return RedirectResponse(storage.presign(media.object_key, media.filename))


@router.get("/credits", response_model=CreditOut)
def credits(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CreditOut:
    account = db.get(CreditAccount, user.id) or CreditAccount(balance=0, reserved=0)
    entries = db.scalars(
        select(CreditLedger)
        .where(CreditLedger.user_id == user.id)
        .order_by(desc(CreditLedger.created_at))
        .limit(30)
    )
    return CreditOut(
        balance=account.balance,
        reserved=account.reserved,
        available=account.balance - account.reserved,
        entries=[
            CreditEntryOut(kind=entry.kind, amount=entry.amount, job_id=entry.job_id, created_at=entry.created_at)
            for entry in entries
        ],
    )
