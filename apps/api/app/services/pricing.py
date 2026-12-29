import math

from app.config import get_settings
from app.errors import api_error


def resolution_rate(height: int) -> float:
    if height <= 1080:
        return 0.25
    if height <= 1440:
        return 0.5
    if height <= 2160:
        return 1.0
    return 2.0


def validate_transfer(duration_seconds: float, size_bytes: int) -> None:
    settings = get_settings()
    if duration_seconds > settings.max_media_seconds:
        raise api_error(413, "duration_limit", "Downloads are limited to 3 hours per item.")
    if size_bytes > settings.max_transfer_bytes:
        raise api_error(413, "size_limit", "Downloads are limited to 60 GB per item.")


def video_quote(duration_seconds: float, height: int, size_bytes: int) -> int:
    validate_transfer(duration_seconds, size_bytes)
    minutes = max(duration_seconds / 60, 0.1)
    return math.ceil(2 + minutes * resolution_rate(height) + size_bytes / 1_000_000_000)


def audio_quote(duration_seconds: float, size_bytes: int) -> int:
    validate_transfer(duration_seconds, size_bytes)
    minutes = max(duration_seconds / 60, 0.1)
    return math.ceil(2 + minutes * 0.05 + size_bytes / 1_000_000_000)


def images_quote(asset_count: int, size_bytes: int) -> int:
    if asset_count < 1 or asset_count > get_settings().max_carousel_items:
        raise api_error(413, "asset_limit", "Select between 1 and 50 image assets.")
    if size_bytes > get_settings().max_transfer_bytes:
        raise api_error(413, "size_limit", "Downloads are limited to 60 GB per item.")
    return math.ceil(2 + 0.5 * asset_count + size_bytes / 1_000_000_000)
