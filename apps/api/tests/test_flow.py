import uuid
from datetime import UTC, datetime, timedelta

from app.database import SessionLocal
from app.models import CreditAccount, DownloadJob, MediaFile
from app.services.storage import get_storage
from conftest import inspect_video, register_verified
from worker import cleanup_expired


def create_job(client, inspection, key=None, mode="video", quality="full_hd", assets=None):
    return client.post(
        "/api/jobs",
        json={
            "inspection_id": inspection["id"],
            "mode": mode,
            "quality": quality,
            "asset_ids": assets or [],
            "idempotency_key": key or str(uuid.uuid4()),
        },
    )


def test_complete_video_flow_and_idempotent_submission(client):
    inspection = inspect_video(client)
    unauthenticated = create_job(client, inspection)
    assert unauthenticated.status_code == 401
    register_verified(client)
    key = str(uuid.uuid4())
    created = create_job(client, inspection, key=key)
    assert created.status_code == 201, created.text
    job_id = created.json()["id"]

    ready = client.get(f"/api/jobs/{job_id}")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready", ready.text
    assert ready.json()["progress"] == 1
    assert ready.json()["file"]["size_bytes"] > 1000
    assert ready.json()["file"]["filename"].endswith(".mp4")

    duplicate = create_job(client, inspection, key=key)
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == job_id
    credits = client.get("/api/credits").json()
    assert credits["balance"] == 444
    assert credits["reserved"] == 0
    assert credits["available"] == 444

    download = client.get(f"/api/jobs/{job_id}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("video/mp4")
    assert len(download.content) == ready.json()["file"]["size_bytes"]
    assert len(client.get("/api/jobs").json()) == 1


def test_highest_audio_and_image_zip(client):
    register_verified(client)
    video = inspect_video(client)
    audio = create_job(client, video, mode="audio", quality="highest")
    assert audio.status_code == 201
    audio_ready = client.get(f"/api/jobs/{audio.json()['id']}").json()
    assert audio_ready["status"] == "ready"
    assert audio_ready["file"]["filename"].endswith(".m4a")

    image = client.post("/api/inspections", json={"url": "https://www.instagram.com/p/ABC123/"}).json()
    assert image["engine"] == "gallery-dl"
    assert image["options"]["images"]["all"]["quote"] == 8
    images = create_job(client, image, mode="images", assets=[asset["id"] for asset in image["assets"]])
    assert images.status_code == 201, images.text
    image_ready = client.get(f"/api/jobs/{images.json()['id']}").json()
    assert image_ready["status"] == "ready"
    assert image_ready["file"]["filename"].endswith(".zip")
    assert client.get(f"/api/jobs/{images.json()['id']}/download").content[:2] == b"PK"


def test_text_only_inspection_persists_caption_and_rejects_jobs(client):
    response = client.post("/api/inspections", json={"url": "https://x.com/creator/status/text-only"})
    assert response.status_code == 201, response.text
    inspection = response.json()
    assert inspection["media_type"] == "text"
    assert inspection["options"] == {}
    assert "second paragraph" in inspection["caption"]
    persisted = client.get(f"/api/inspections/{inspection['id']}")
    assert persisted.json()["caption"] == inspection["caption"]

    register_verified(client)
    rejected = create_job(client, inspection)
    assert rejected.status_code == 400
    assert rejected.json()["detail"]["code"] == "mode_unavailable"
    assert client.get("/api/credits").json()["available"] == 450


def test_failure_releases_entire_reservation(client, monkeypatch):
    import worker

    register_verified(client)
    inspection = inspect_video(client)
    monkeypatch.setattr(worker, "download_ytdlp", lambda *args: (_ for _ in ()).throw(RuntimeError("boom")))
    created = create_job(client, inspection)
    assert created.status_code == 201
    failed = client.get(f"/api/jobs/{created.json()['id']}").json()
    assert failed["status"] == "failed"
    assert failed["error_code"] == "download_failed"
    credits = client.get("/api/credits").json()
    assert credits["balance"] == 450
    assert credits["available"] == 450
    assert credits["reserved"] == 0


def test_cancel_releases_entire_reservation(client, monkeypatch):
    from app.routers import jobs

    monkeypatch.setattr(jobs, "dispatch_job", lambda job_id: None)
    register_verified(client)
    inspection = inspect_video(client)
    created = create_job(client, inspection)
    assert created.json()["status"] == "queued"
    cancelled = client.post(f"/api/jobs/{created.json()['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert client.get("/api/credits").json()["available"] == 450


def test_insufficient_credit_does_not_create_job(client):
    register_verified(client)
    inspection = inspect_video(client)
    with SessionLocal() as db:
        account = db.scalar(__import__("sqlalchemy").select(CreditAccount))
        account.balance = 5
        db.commit()
    response = create_job(client, inspection)
    assert response.status_code == 402
    assert response.json()["detail"]["code"] == "insufficient_credits"
    with SessionLocal() as db:
        assert db.query(DownloadJob).count() == 0
        assert db.query(CreditAccount).one().reserved == 0


def test_expired_file_is_deleted_and_not_downloadable(client):
    register_verified(client)
    inspection = inspect_video(client)
    created = create_job(client, inspection)
    job_id = created.json()["id"]
    with SessionLocal() as db:
        media = db.get(MediaFile, job_id)
        path = get_storage().path_for(media.object_key)
        assert path.is_file()
        media.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    assert cleanup_expired() == 1
    assert not path.exists()
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "expired"
    assert client.get(f"/api/jobs/{job_id}/download").status_code == 410
