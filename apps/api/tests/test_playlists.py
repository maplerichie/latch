import io
import uuid
import zipfile
from pathlib import Path

import yt_dlp

import worker
from app.config import Settings
from app.models import DownloadJob
from conftest import register_verified

real_download_ytdlp = worker.download_ytdlp


def inspect_playlist(client):
    response = client.post("/api/inspections", json={"url": "https://www.youtube.com/playlist?list=PLfixture"})
    assert response.status_code == 201, response.text
    return response.json()


def create_playlist_job(client, inspection, assets):
    return client.post("/api/jobs", json={
        "inspection_id": inspection["id"],
        "mode": "video",
        "quality": "full_hd",
        "asset_ids": assets,
        "idempotency_key": str(uuid.uuid4()),
    })


def test_playlist_selection_has_aggregate_quote_and_zip_output(client):
    register_verified(client)
    inspection = inspect_playlist(client)
    selected = inspection["assets"][:2]
    expected_quote = sum(asset["options"]["video"]["full_hd"]["quote"] for asset in selected)
    expected_bytes = sum(asset["options"]["video"]["full_hd"]["estimated_bytes"] for asset in selected)
    response = create_playlist_job(client, inspection, [asset["id"] for asset in selected])
    assert response.status_code == 201, response.text
    assert response.json()["quote"] == expected_quote

    with worker.SessionLocal() as db:
        job = db.get(DownloadJob, response.json()["id"])
        assert job.estimated_bytes == expected_bytes
        assert job.duration_seconds == 180
        assert job.asset_selection == [asset["id"] for asset in selected]

    ready = client.get(f"/api/jobs/{response.json()['id']}")
    assert ready.json()["status"] == "ready", ready.text
    assert ready.json()["file"]["filename"].endswith(".zip")
    archive = client.get(f"/api/jobs/{response.json()['id']}/download")
    assert archive.status_code == 200
    with zipfile.ZipFile(io.BytesIO(archive.content)) as zipped:
        assert len(zipped.namelist()) == 2
        assert all(name.endswith(".mp4") for name in zipped.namelist())
    assert client.get("/api/credits").json()["balance"] == 450 - expected_quote


def test_playlist_defaults_empty_selection_deduplicates_and_rejects_unknown(client):
    register_verified(client)
    inspection = inspect_playlist(client)
    empty = create_playlist_job(client, inspection, [])
    assert empty.status_code == 201
    assert empty.json()["quote"] == sum(asset["options"]["video"]["full_hd"]["quote"] for asset in inspection["assets"])
    unknown = create_playlist_job(client, inspection, ["not-in-playlist"])
    assert unknown.status_code == 400
    duplicate = create_playlist_job(client, inspection, ["playlist-1", "playlist-1", "playlist-2"])
    assert duplicate.status_code == 201
    assert duplicate.json()["quote"] == sum(asset["options"]["video"]["full_hd"]["quote"] for asset in inspection["assets"][:2])
    assert client.get("/api/credits").json()["available"] == 450 - empty.json()["quote"] - duplicate.json()["quote"]


def test_playlist_aggregate_duration_limit(client, monkeypatch):
    register_verified(client)
    inspection = inspect_playlist(client)
    monkeypatch.setattr("app.services.pricing.get_settings", lambda: Settings(max_media_seconds=100))
    response = create_playlist_job(client, inspection, [asset["id"] for asset in inspection["assets"]])
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "duration_limit"
    assert client.get("/api/credits").json()["available"] == 450


def test_worker_downloads_selected_playlist_items_and_prefers_https(tmp_path: Path, monkeypatch):
    captured = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def extract_info(self, url, download):
            assert url == "https://www.youtube.com/playlist?list=PLfixture"
            assert download is True
            (tmp_path / "01 First.mp4").write_bytes(b"first")
            (tmp_path / "02 Second.mp4").write_bytes(b"second")
            return {}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(worker, "download_ytdlp", real_download_ytdlp)
    job = DownloadJob(
        id=str(uuid.uuid4()),
        canonical_url="https://www.youtube.com/playlist?list=PLfixture",
        platform="youtube",
        mode="video",
        quality="full_hd",
        title="Playlist",
    )
    output = worker.download_ytdlp(job, tmp_path, [
        {"id": "first", "label": "First", "position": 1},
        {"id": "second", "label": "Second", "position": 2},
    ])
    assert captured["playlist_items"] == "1,2"
    assert "[protocol^=https]" in captured["format"]
    assert captured["retries"] == 5
    assert captured["fragment_retries"] == 5
    assert output.name == "latch-playlist.zip"
    with zipfile.ZipFile(output) as zipped:
        assert len(zipped.namelist()) == 2
        assert zipped.read(zipped.namelist()[0]) == b"first"
        assert zipped.read(zipped.namelist()[1]) == b"second"
