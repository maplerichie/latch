from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Latch"
    environment: str = "development"
    secret_key: str = "development-only-change-me"
    database_url: str = "sqlite:///./data/latch.db"
    redis_url: str = "redis://localhost:6379/0"
    job_backend: str = "background"
    storage_backend: str = "local"
    local_storage_path: str = "./data/files"
    resend_api_key: str = ""
    email_from: str = ""
    captcha_provider: str = "disabled"
    altcha_hmac_key: str = ""
    altcha_key_secret: str = ""
    altcha_cost: int = 5000
    altcha_challenge_ttl_seconds: int = 1200
    ads_provider: str = "none"
    adsense_client_id: str = ""
    ads_slot_home: str = ""
    ads_slot_download: str = ""
    ads_slot_processing: str = ""
    ads_slot_history: str = ""
    auto_create_tables: bool = True
    cookie_secure: bool = False
    expose_dev_tokens: bool = True
    app_base_url: str = "http://localhost:3000"
    public_download_base_url: str = "http://localhost:8000"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_bucket: str = "latch-downloads"
    s3_access_key: str = "latch"
    s3_secret_key: str = "latch-development-secret"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "Latch <no-reply@example.com>"
    signup_credits: int = 450
    max_media_seconds: int = 3 * 60 * 60
    max_transfer_bytes: int = 60_000_000_000
    file_ttl_seconds: int = 60 * 60
    session_ttl_days: int = 30
    inspection_ttl_seconds: int = 60 * 60
    max_carousel_items: int = 50
    max_playlist_items: int = 25
    instagram_cookie_file: str = ""
    worker_timeout_seconds: int = 2 * 60 * 60
    worker_scratch_path: str = "./data/scratch"
    min_free_disk_bytes: int = 20_000_000_000
    scratch_reserve_multiplier: float = 2.2
    max_active_jobs: int = 2
    heavy_job_bytes: int = 10_000_000_000
    heavy_job_seconds: int = 30 * 60
    worker_heartbeat_seconds: int = 15
    worker_stale_after_seconds: int = 180
    worker_max_attempts: int = 3
    turnstile_secret_key: str = ""
    turnstile_site_key: str = ""

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def ensure_data_directory(self) -> None:
        if self.database_url.startswith("sqlite:///"):
            Path(self.database_url.removeprefix("sqlite:///")).parent.mkdir(
                parents=True, exist_ok=True
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
