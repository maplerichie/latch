import os
import shutil
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.update(
    DATABASE_URL="sqlite:///./data/test-latch.db",
    JOB_BACKEND="background",
    STORAGE_BACKEND="local",
    LOCAL_STORAGE_PATH="./data/test-files",
    WORKER_SCRATCH_PATH="./data/test-scratch",
    EXPOSE_DEV_TOKENS="true",
    AUTO_CREATE_TABLES="true",
    SIGNUP_CREDITS="450",
)

from app.config import get_settings
from app.database import Base, engine
from app.main import app
from app.routers import auth, inspections, jobs
from doubles import download_gallery_fixture, download_video_fixture, inspection_fixture
import worker


@pytest.fixture(autouse=True)
def reset_database(monkeypatch):
    get_settings.cache_clear()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    shutil.rmtree("./data/test-files", ignore_errors=True)
    shutil.rmtree("./data/test-scratch", ignore_errors=True)
    Path("./data/test-files").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(auth, "rate_limit", lambda *args: None)
    monkeypatch.setattr(inspections, "rate_limit", lambda *args: None)
    monkeypatch.setattr(jobs, "rate_limit", lambda *args: None)
    monkeypatch.setattr(inspections, "inspect_url", inspection_fixture)
    monkeypatch.setattr(worker, "download_ytdlp", download_video_fixture)
    monkeypatch.setattr(worker, "download_gallery", download_gallery_fixture)
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def register_verified(client: TestClient, email: str | None = None) -> dict:
    email = email or f"user-{uuid.uuid4()}@example.com"
    response = client.post("/api/auth/register", json={"email": email, "password": "correct-horse-42"})
    assert response.status_code == 201, response.text
    token = response.json()["dev_verification_token"]
    verified = client.post("/api/auth/verify", json={"token": token})
    assert verified.status_code == 200, verified.text
    return verified.json()["user"]


def inspect_video(client: TestClient) -> dict:
    response = client.post(
        "/api/inspections",
        json={"url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ"},
    )
    assert response.status_code == 201, response.text
    return response.json()
