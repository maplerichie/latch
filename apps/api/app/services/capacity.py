import shutil
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import DownloadJob

ACTIVE_STATUSES = ("downloading", "processing", "uploading")


class CapacityUnavailable(Exception):
    pass


def check_disk_capacity(estimated_bytes: int, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    path = Path(settings.worker_scratch_path)
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(path).free
    required = settings.min_free_disk_bytes + int(estimated_bytes * settings.scratch_reserve_multiplier)
    if free < required:
        raise CapacityUnavailable("insufficient_disk")


def check_concurrency(
    db: Session,
    estimated_bytes: int,
    duration_seconds: float | None,
    settings: Settings | None = None,
    exclude_job_id: str | None = None,
) -> None:
    settings = settings or get_settings()
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(731942)"))
    statement = select(DownloadJob).where(DownloadJob.status.in_(ACTIVE_STATUSES))
    if exclude_job_id:
        statement = statement.where(DownloadJob.id != exclude_job_id)
    if bind.dialect.name == "postgresql":
        statement = statement.with_for_update()
    active = db.scalars(statement).all()
    if len(active) >= settings.max_active_jobs:
        raise CapacityUnavailable("worker_capacity")
    heavy = estimated_bytes > settings.heavy_job_bytes or (duration_seconds or 0) > settings.heavy_job_seconds
    if heavy and any(
        job.estimated_bytes > settings.heavy_job_bytes or (job.duration_seconds or 0) > settings.heavy_job_seconds
        for job in active
    ):
        raise CapacityUnavailable("heavy_job_capacity")


def ensure_job_admission(
    db: Session,
    estimated_bytes: int,
    duration_seconds: float | None,
    settings: Settings | None = None,
    exclude_job_id: str | None = None,
) -> None:
    check_disk_capacity(estimated_bytes, settings)
    check_concurrency(db, estimated_bytes, duration_seconds, settings, exclude_job_id)
