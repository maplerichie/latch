import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import redis
from sqlalchemy import text

from app.config import get_settings
from app.database import Base, engine
from app.errors import api_error
from app.routers import admin, auth, inspections, jobs
from app.services.storage import get_storage
from app import models  # noqa: F401


def validate_production_settings(settings) -> None:
    if not settings.is_production:
        return
    insecure_markers = ("development-only", "replace-with", "local-development")
    if any(marker in settings.secret_key for marker in insecure_markers) or len(settings.secret_key) < 32:
        raise RuntimeError("SECRET_KEY must be changed to at least 32 random characters in production")
    if settings.expose_dev_tokens:
        raise RuntimeError("EXPOSE_DEV_TOKENS must be false in production")
    if not settings.app_base_url.startswith("https://"):
        raise RuntimeError("PUBLIC_ORIGIN must use HTTPS in production")
    if any("replace-with" in value for value in (settings.database_url, settings.s3_access_key, settings.s3_secret_key)):
        raise RuntimeError("Database and object-store placeholder credentials must be replaced")
    if not settings.resend_api_key and not settings.smtp_host:
        raise RuntimeError("RESEND_API_KEY or SMTP_HOST is required for production email verification")
    if "example.com" in (settings.email_from or settings.smtp_from).lower():
        raise RuntimeError("EMAIL_FROM must use a verified production sender")
    if settings.captcha_provider == "altcha":
        if any("replace-with" in value for value in (settings.altcha_hmac_key, settings.altcha_key_secret)):
            raise RuntimeError("ALTCHA placeholder secrets must be replaced")
        if len(settings.altcha_hmac_key) < 32 or len(settings.altcha_key_secret) < 32:
            raise RuntimeError("ALTCHA_HMAC_KEY and ALTCHA_KEY_SECRET must contain at least 32 random characters")
    elif settings.captcha_provider == "turnstile":
        if not settings.turnstile_secret_key or not settings.turnstile_site_key:
            raise RuntimeError("TURNSTILE_SECRET_KEY and TURNSTILE_SITE_KEY are required for Turnstile")
    else:
        raise RuntimeError("CAPTCHA_PROVIDER must be altcha or turnstile in production")
    if settings.ads_provider == "adsense":
        if not settings.adsense_client_id.startswith("ca-pub-"):
            raise RuntimeError("ADSENSE_CLIENT_ID must be a valid public publisher ID")
        if not all((settings.ads_slot_home, settings.ads_slot_download, settings.ads_slot_processing, settings.ads_slot_history)):
            raise RuntimeError("All ADS_SLOT_* values are required when AdSense is enabled")
    elif settings.ads_provider != "none":
        raise RuntimeError("ADS_PROVIDER must be none or adsense")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    validate_production_settings(settings)
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Latch API", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.get("/api/health/live")
def live() -> dict:
    return {"status": "ok"}


@app.get("/api/health/ready")
def ready() -> dict:
    settings = get_settings()
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    if settings.job_backend == "rq":
        redis.Redis.from_url(settings.redis_url, socket_timeout=1).ping()
    scratch = Path(settings.worker_scratch_path)
    scratch.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(scratch).free < settings.min_free_disk_bytes:
        raise api_error(503, "insufficient_disk", "Download storage is below its safety watermark.")
    get_storage()
    return {"status": "ready"}


@app.get("/api/config")
def public_config() -> dict:
    settings = get_settings()
    return {
        "name": settings.app_name,
        "signup_credits": settings.signup_credits,
        "turnstile_site_key": settings.turnstile_site_key,
        "captcha_provider": settings.captcha_provider,
        "ads": {
            "provider": settings.ads_provider,
            "client_id": settings.adsense_client_id,
            "slots": {
                "home": settings.ads_slot_home,
                "download": settings.ads_slot_download,
                "processing": settings.ads_slot_processing,
                "history": settings.ads_slot_history,
            },
        },
        "file_ttl_seconds": settings.file_ttl_seconds,
    }


app.include_router(auth.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(inspections.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
