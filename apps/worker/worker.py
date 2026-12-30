import mimetypes
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select, update

from app.config import get_settings
from app.database import SessionLocal
from app.models import CaptchaSolution, DownloadJob, MediaFile
from app.services.capacity import CapacityUnavailable, ensure_job_admission
from app.services.credits import capture, release
from app.services.storage import get_storage


class DownloadCancelled(Exception):
    pass


class OutputTooLarge(Exception):
    pass


class JobSuperseded(Exception):
    pass


class JobHeartbeat:
    def __init__(self, job_id: str, attempt: int) -> None:
        self.job_id = job_id
        self.attempt = attempt
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def run(self) -> None:
        while not self.stopped.wait(get_settings().worker_heartbeat_seconds):
            db = SessionLocal()
            try:
                db.execute(
                    update(DownloadJob)
                    .where(
                        DownloadJob.id == self.job_id,
                        DownloadJob.attempt_count == self.attempt,
                        DownloadJob.status.in_(("downloading", "processing", "uploading")),
                    )
                    .values(heartbeat_at=datetime.now(UTC))
                )
                db.commit()
            except Exception:
                db.rollback()
                return
            finally:
                db.close()

    def stop(self) -> None:
        self.stopped.set()
        self.thread.join(timeout=2)


def terminate_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)


def safe_filename(value: str, fallback: str = "latch-download") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "", value).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned or fallback)[:120]


def media_files(directory: Path) -> list[Path]:
    ignored = {".part", ".ytdl", ".json", ".description", ".tmp", ".zip"}
    return sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() not in ignored and not path.name.startswith("temp")
    )


def newest_media_file(directory: Path) -> Path:
    files = media_files(directory)
    if not files:
        raise RuntimeError("Downloader produced no output")
    return max(files, key=lambda path: path.stat().st_size)



def download_ytdlp(job: DownloadJob, directory: Path, selected_assets: list[dict]) -> Path:
    import yt_dlp

    settings = get_settings()
    output_template = str(directory / "%(title).80B-%(id)s.%(ext)s")
    options = {
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "continuedl": True,
        "retries": 5,
        "fragment_retries": 5,
        "socket_timeout": 30,
        "cachedir": False,
        "restrictfilenames": True,
        "windowsfilenames": True,
    }
    if job.platform == "instagram" and settings.instagram_cookie_file:
        options["cookiefile"] = settings.instagram_cookie_file
    if selected_assets:
        options["noplaylist"] = False
        options["playlist_items"] = ",".join(str(asset["position"]) for asset in selected_assets)
        if len(selected_assets) > 1:
            options["outtmpl"] = str(directory / "%(playlist_index)02d-%(title).80B-%(id)s.%(ext)s")

    if job.mode == "audio":
        options["format"] = "bestaudio[protocol^=https]/bestaudio/best"
        options["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "best"}]
    elif job.quality == "highest":
        options["format"] = "bestvideo[protocol^=https]+bestaudio[protocol^=https]/bestvideo+bestaudio/best"
        options["merge_output_format"] = "mkv"
    else:
        options["format"] = (
            "bestvideo[height<=1080][ext=mp4][protocol^=https]+bestaudio[ext=m4a][protocol^=https]/"
            "bestvideo[height<=1080][protocol^=https]+bestaudio[protocol^=https]/"
            "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/"
            "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
        )
        options["merge_output_format"] = "mp4"

    db = SessionLocal()
    downloaded_by_file: dict[str, int] = {}
    last_update = 0.0

    def progress(update: dict) -> None:
        nonlocal last_update
        current = db.get(DownloadJob, job.id)
        if not current:
            raise DownloadCancelled()
        db.refresh(current)
        if current.status == "cancelled":
            raise DownloadCancelled()
        if current.attempt_count != job.attempt_count:
            raise JobSuperseded()
        info = update.get("info_dict") or {}
        key = str(info.get("filename") or info.get("id") or "default")
        downloaded_by_file[key] = int(update.get("downloaded_bytes") or downloaded_by_file[key])
        if sum(downloaded_by_file.values()) > settings.max_transfer_bytes:
            raise OutputTooLarge()
        now = time.monotonic()
        if now - last_update > 0.5 and update.get("status") == "downloading":
            total = update.get("total_bytes") or update.get("total_bytes_estimate") or 0
            fraction = min(sum(downloaded_by_file.values()) / job.estimated_bytes, 1) if job.estimated_bytes else 0
            if not fraction and total:
                fraction = min(update.get("downloaded_bytes", 0) / total, 1)
            current.progress = 0.05 + fraction * 0.7
            current.status = "downloading"
            current.heartbeat_at = datetime.now(UTC)
            db.commit()
            last_update = now

    options["progress_hooks"] = [progress]
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(job.canonical_url, download=True)
            if len(selected_assets) > 1:
                return make_zip(media_files(directory), directory, "latch-playlist.zip")
            requested = info.get("requested_downloads") or []
            for item in requested:
                if item.get("filepath") and Path(item["filepath"]).is_file():
                    return Path(item["filepath"])
            if info.get("filepath") and Path(info["filepath"]).is_file():
                return Path(info["filepath"])
        return newest_media_file(directory)
    finally:
        db.close()


def make_zip(paths: list[Path], directory: Path, filename: str = "latch-images.zip") -> Path:
    if not paths:
        raise RuntimeError("Downloader produced no output")
    output = directory / filename
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for index, path in enumerate(paths, start=1):
            archive.write(path, arcname=f"{index:02d}-{safe_filename(path.name)}")
    return output


def download_gallery(job: DownloadJob, directory: Path, selected_assets: list[dict]) -> Path:
    settings = get_settings()
    command = [
        "gallery-dl",
        "-d", str(directory),
        "--filename", "{num}_{filename}.{extension}",
        "--no-mtime",
        "--quiet",
    ]
    if settings.instagram_cookie_file:
        command.extend(["--cookies", settings.instagram_cookie_file])
    if selected_assets:
        positions = ", ".join(str(int(asset["position"])) for asset in selected_assets)
        command.extend(["--filter", f"num in ({positions})"])
    command.append(job.canonical_url)
    process = subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    db = SessionLocal()
    deadline = time.monotonic() + settings.worker_timeout_seconds
    try:
        while process.poll() is None:
            current = db.get(DownloadJob, job.id)
            db.refresh(current)
            if current.status == "cancelled":
                terminate_process(process)
                raise DownloadCancelled()
            if current.attempt_count != job.attempt_count:
                terminate_process(process)
                raise JobSuperseded()
            if time.monotonic() >= deadline:
                terminate_process(process)
                raise subprocess.TimeoutExpired(command, settings.worker_timeout_seconds)
            time.sleep(0.25)
        _, stderr = process.communicate(timeout=5)
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command, stderr=stderr)
    finally:
        terminate_process(process)
        db.close()
    images = sorted(
        path for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower().lstrip(".") in {"jpg", "jpeg", "png", "webp", "avif", "gif"}
    )
    if not images:
        raise RuntimeError("No images downloaded")
    return images[0] if len(images) == 1 else make_zip(images, directory)


def requeue_deferred(job_id: str) -> None:
    settings = get_settings()
    if settings.job_backend != "rq":
        return
    import redis
    from rq import Queue

    connection = redis.Redis.from_url(settings.redis_url)
    Queue("downloads", connection=connection).enqueue_in(
        timedelta(seconds=30),
        "worker.process_job",
        job_id,
        job_timeout=settings.worker_timeout_seconds,
    )


def process_job(job_id: str) -> None:
    settings = get_settings()
    scratch_root = Path(settings.worker_scratch_path).resolve()
    scratch_root.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    storage = get_storage()
    heartbeat = None
    directory = None
    attempt = 0
    try:
        job = db.get(DownloadJob, job_id)
        if not job or job.status != "queued":
            return
        try:
            ensure_job_admission(
                db,
                job.estimated_bytes,
                job.duration_seconds,
                exclude_job_id=job.id,
            )
        except CapacityUnavailable:
            db.rollback()
            requeue_deferred(job_id)
            return
        job = db.scalar(select(DownloadJob).where(DownloadJob.id == job_id).with_for_update())
        if not job or job.status != "queued":
            return
        attempt = job.attempt_count + 1
        job.attempt_count = attempt
        job.status = "downloading"
        job.progress = 0.02
        job.error_code = None
        job.heartbeat_at = datetime.now(UTC)
        db.commit()
        directory = scratch_root / f"{job_id}-{attempt}"
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True)
        heartbeat = JobHeartbeat(job_id, attempt)
        heartbeat.start()
        inspection = job.inspection if hasattr(job, "inspection") else None
        if inspection is None:
            from app.models import Inspection

            inspection = db.get(Inspection, job.inspection_id)
        selected_assets = [
            asset for asset in (inspection.assets or []) if str(asset.get("id")) in set(job.asset_selection or [])
        ]
        if job.mode == "images":
            output = download_gallery(job, directory, selected_assets)
        else:
            output = download_ytdlp(job, directory, selected_assets)

        job = db.scalar(select(DownloadJob).where(DownloadJob.id == job_id).with_for_update())
        if not job or job.attempt_count != attempt:
            raise JobSuperseded()
        if job.status == "cancelled":
            raise DownloadCancelled()
        job.status = "processing"
        job.progress = 0.85
        job.heartbeat_at = datetime.now(UTC)
        db.commit()
        if output.stat().st_size > settings.max_transfer_bytes:
            raise OutputTooLarge()
        job.status = "uploading"
        job.progress = 0.95
        job.heartbeat_at = datetime.now(UTC)
        db.commit()

        extension = output.suffix.lower()
        content_type = mimetypes.guess_type(output.name)[0] or "application/octet-stream"
        filename = f"{safe_filename(job.title)}{extension}"
        object_key = f"{job.id}/output{extension}"
        storage.put(output, object_key, content_type)
        media = MediaFile(
            job_id=job.id,
            object_key=object_key,
            filename=filename,
            content_type=content_type,
            size_bytes=output.stat().st_size,
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.file_ttl_seconds),
        )
        db.add(media)
        capture(db, job)
        job.status = "ready"
        job.progress = 1.0
        job.heartbeat_at = datetime.now(UTC)
        db.commit()
    except DownloadCancelled:
        job = db.get(DownloadJob, job_id)
        if job and job.attempt_count == attempt:
            job.status = "cancelled"
            job.error_code = job.error_code or "cancelled_by_user"
            release(db, job)
            db.commit()
    except JobSuperseded:
        db.rollback()
    except Exception as exc:
        job = db.get(DownloadJob, job_id)
        if job and job.attempt_count == attempt and job.status not in {"ready", "cancelled"}:
            job.status = "failed"
            job.error_code = "output_too_large" if isinstance(exc, OutputTooLarge) else "download_failed"
            release(db, job)
            db.commit()
    finally:
        if heartbeat:
            heartbeat.stop()
        db.close()
        if directory:
            shutil.rmtree(directory, ignore_errors=True)


def recover_stale_jobs() -> list[str]:
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(seconds=settings.worker_stale_after_seconds)
    db = SessionLocal()
    retry_ids: list[str] = []
    try:
        statement = select(DownloadJob).where(
            DownloadJob.status.in_(("downloading", "processing", "uploading")),
            DownloadJob.heartbeat_at < cutoff,
        )
        if db.get_bind().dialect.name == "postgresql":
            statement = statement.with_for_update(skip_locked=True)
        jobs = db.scalars(statement).all()
        for job in jobs:
            if job.attempt_count >= settings.worker_max_attempts:
                job.status = "failed"
                job.error_code = "worker_interrupted"
                release(db, job)
            else:
                job.status = "queued"
                job.error_code = None
                job.heartbeat_at = None
                retry_ids.append(job.id)
        db.commit()
    finally:
        db.close()
    if retry_ids:
        from app.routers.jobs import dispatch_job

        for job_id in retry_ids:
            dispatch_job(job_id)
    return retry_ids


def cleanup_expired() -> int:
    from sqlalchemy import select

    db = SessionLocal()
    storage = get_storage()
    count = 0
    try:
        files = db.scalars(select(MediaFile).where(MediaFile.expires_at <= datetime.now(UTC))).all()
        for media in files:
            storage.delete(media.object_key)
            media.job.status = "expired"
            db.delete(media)
            count += 1
        db.execute(delete(CaptchaSolution).where(CaptchaSolution.expires_at <= datetime.now(UTC)))
        db.commit()
        return count
    finally:
        db.close()
