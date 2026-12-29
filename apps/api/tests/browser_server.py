import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
os.environ.update(
    ENVIRONMENT="development",
    DATABASE_URL=f"sqlite:///{ROOT / 'data' / 'browser-latch.db'}",
    JOB_BACKEND="background",
    STORAGE_BACKEND="local",
    LOCAL_STORAGE_PATH=str(ROOT / "data" / "browser-files"),
    WORKER_SCRATCH_PATH=str(ROOT / "data" / "browser-scratch"),
    EXPOSE_DEV_TOKENS="true",
    AUTO_CREATE_TABLES="true",
    SIGNUP_CREDITS="450",
)

import uvicorn

from app.database import Base, engine
from app.main import app
from app.routers import auth, inspections, jobs
from doubles import download_gallery_fixture, download_video_fixture, inspection_fixture
import worker

inspections.inspect_url = inspection_fixture
worker.download_ytdlp = download_video_fixture
worker.download_gallery = download_gallery_fixture
auth.rate_limit = lambda *args: None
inspections.rate_limit = lambda *args: None
jobs.rate_limit = lambda *args: None
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8011)
