import subprocess
import threading
import time
import uuid
from collections import namedtuple
from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings
from app.database import SessionLocal
from app.models import CreditAccount, DownloadJob
from app.services.capacity import CapacityUnavailable, check_concurrency
from conftest import inspect_video, register_verified
from worker import download_gallery, recover_stale_jobs


def create_job(client, inspection):
    return client.post("/api/jobs", json={
        "inspection_id": inspection["id"],
        "mode": "video",
        "quality": "full_hd",
        "asset_ids": [],
        "idempotency_key": str(uuid.uuid4()),
    })


def test_job_persists_resource_estimates_and_heartbeat(client):
    register_verified(client)
    inspection = inspect_video(client)
    created = create_job(client, inspection)
    assert created.status_code == 201, created.text
    with SessionLocal() as db:
        job = db.get(DownloadJob, created.json()["id"])
        assert job.estimated_bytes == 600_000_000
        assert job.duration_seconds == 600
        assert job.attempt_count == 1
        assert job.heartbeat_at is not None


def test_disk_watermark_rejects_before_reserving_credits(client, monkeypatch):
    monkeypatch.setattr("app.routers.jobs.dispatch_job", lambda job_id: None)
    usage = namedtuple("usage", "total used free")(100, 100, 0)
    monkeypatch.setattr("app.services.capacity.shutil.disk_usage", lambda path: usage)
    register_verified(client)
    inspection = inspect_video(client)
    response = create_job(client, inspection)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "capacity_unavailable"
    with SessionLocal() as db:
        assert db.query(DownloadJob).count() == 0
        assert db.query(CreditAccount).one().reserved == 0


def test_heavy_and_global_concurrency_limits(client):
    register_verified(client)
    inspection = inspect_video(client)
    settings = Settings(max_active_jobs=2, heavy_job_bytes=100, heavy_job_seconds=60)
    with SessionLocal() as db:
        job = db.query(DownloadJob).first()
        assert job is None
        user_id = db.query(CreditAccount).one().user_id
        db.add(DownloadJob(
            user_id=user_id,
            inspection_id=inspection["id"],
            canonical_url="https://www.youtube.com/watch?v=active",
            platform="youtube",
            engine="yt-dlp",
            title="Active heavy job",
            mode="video",
            quality="highest",
            quote=1,
            estimated_bytes=101,
            duration_seconds=30,
            status="downloading",
            idempotency_key=str(uuid.uuid4()),
        ))
        db.commit()
        with pytest.raises(CapacityUnavailable, match="heavy_job_capacity"):
            check_concurrency(db, 101, 30, settings)
        check_concurrency(db, 50, 30, settings)


def test_stale_job_requeues_once_then_fails_after_final_attempt(client, monkeypatch):
    from app.routers import jobs

    queued = []
    monkeypatch.setattr(jobs, "dispatch_job", queued.append)
    register_verified(client)
    inspection = inspect_video(client)
    created = create_job(client, inspection)
    job_id = created.json()["id"]
    with SessionLocal() as db:
        job = db.get(DownloadJob, job_id)
        job.status = "downloading"
        job.attempt_count = 1
        job.heartbeat_at = datetime.now(UTC) - timedelta(minutes=10)
        db.commit()

    queued.clear()
    assert recover_stale_jobs() == [job_id]
    assert queued == [job_id]
    with SessionLocal() as db:
        job = db.get(DownloadJob, job_id)
        assert job.status == "queued"
        assert job.heartbeat_at is None
        assert db.query(CreditAccount).one().reserved == 6
        job.status = "downloading"
        job.attempt_count = 3
        job.heartbeat_at = datetime.now(UTC) - timedelta(minutes=10)
        db.commit()

    assert recover_stale_jobs() == []
    with SessionLocal() as db:
        job = db.get(DownloadJob, job_id)
        assert job.status == "failed"
        assert job.error_code == "worker_interrupted"
        assert db.query(CreditAccount).one().reserved == 0


def test_gallery_subprocess_is_killed_on_cancellation(client, monkeypatch):
    import worker

    monkeypatch.setattr("app.routers.jobs.dispatch_job", lambda job_id: None)
    register_verified(client)
    inspection = inspect_video(client)
    created = create_job(client, inspection)
    job_id = created.json()["id"]
    with SessionLocal() as db:
        job = db.get(DownloadJob, job_id)
        job.status = "downloading"
        job.attempt_count = 1
        db.commit()
        detached = db.get(DownloadJob, job_id)
        db.expunge(detached)

    real_popen = subprocess.Popen
    processes = []

    def fake_popen(command, **kwargs):
        process = real_popen(
            ["sleep", "30"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        processes.append(process)
        return process

    def cancel():
        time.sleep(0.5)
        with SessionLocal() as db:
            job = db.get(DownloadJob, job_id)
            job.status = "cancelled"
            db.commit()

    monkeypatch.setattr(worker.subprocess, "Popen", fake_popen)
    thread = threading.Thread(target=cancel)
    thread.start()
    started = time.monotonic()
    with pytest.raises(worker.DownloadCancelled):
        download_gallery(detached, __import__("pathlib").Path("/tmp"), [])
    thread.join()
    assert time.monotonic() - started < 5
    assert processes[0].poll() is not None
