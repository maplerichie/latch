import json
import math
import subprocess
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException

from app.config import get_settings
from app.errors import api_error
from app.services.pricing import audio_quote, images_quote, validate_transfer, video_quote
from app.services.urls import Route, detect_route

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "avif", "gif"}


@dataclass
class InspectionData:
    canonical_url: str
    platform: str
    engine: str
    media_type: str
    title: str
    thumbnail: str | None
    duration_seconds: float | None
    options: dict
    assets: list[dict]
    caption: str = ""


def clean_title(value: Any) -> str:
    title = " ".join(str(value or "Untitled media").split())
    return title[:300]


def clean_caption(value: Any) -> str:
    if value is None:
        return ""
    normalized = str(value).replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    return "\n".join(line.rstrip() for line in normalized.split("\n")).strip()[:20_000].rstrip()


def caption_from(info: dict) -> str:
    return next((text for key in ("description", "caption", "title") if (text := clean_caption(info.get(key)))), "")


def format_size(fmt: dict, duration: float) -> int:
    exact = fmt.get("filesize") or fmt.get("filesize_approx")
    if exact:
        return int(exact)
    bitrate = fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr")
    if bitrate and duration:
        return int(float(bitrate) * 1000 * duration / 8)
    return 0


def video_score(fmt: dict, compatible: bool = False) -> tuple:
    codec = str(fmt.get("vcodec") or "")
    preference = 1 if compatible and fmt.get("ext") == "mp4" and codec.startswith(("avc", "h264")) else 0
    direct = 1 if fmt.get("protocol") == "https" else 0
    return (
        int(fmt.get("height") or 0),
        direct,
        preference,
        float(fmt.get("tbr") or fmt.get("vbr") or 0),
        float(fmt.get("fps") or 0),
    )


def audio_score(fmt: dict) -> tuple:
    return (1 if fmt.get("protocol") == "https" else 0, float(fmt.get("abr") or fmt.get("tbr") or 0), 1 if fmt.get("ext") in {"m4a", "webm"} else 0)


def fallback_video_bytes(duration: float, height: int) -> int:
    if height <= 1080:
        mbps = 8
    elif height <= 2160:
        mbps = 40
    else:
        mbps = 100
    return int(duration * mbps * 1_000_000 / 8)


def probe_duration(info: dict) -> float:
    direct_url = info.get("url")
    if not direct_url:
        direct_url = next((fmt.get("url") for fmt in reversed(info.get("formats") or []) if fmt.get("url")), None)
    if not direct_url:
        return 0
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1"]
    headers = info.get("http_headers") or {}
    if headers:
        command.extend(["-headers", "".join(f"{key}: {value}\r\n" for key, value in headers.items())])
    command.append(direct_url)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
        return float(result.stdout.strip())
    except (subprocess.SubprocessError, ValueError, OSError):
        return 0


def build_video_options(info: dict) -> dict:
    duration = float(info.get("duration") or 0)
    if duration <= 0:
        duration = probe_duration(info)
    if duration <= 0:
        raise api_error(415, "unsupported_content", "Live or unknown-duration media is not supported.")
    validate_transfer(duration, 0)
    formats = info.get("formats") or []
    if not formats and info.get("url") and info.get("vcodec") != "none":
        formats = [info]
    videos = [f for f in formats if f.get("vcodec") not in {None, "none"}]
    combined = [f for f in videos if f.get("acodec") not in {None, "none"}]
    videos_only = [f for f in videos if f.get("acodec") == "none"]
    video_pool = videos_only or videos
    audios = [f for f in formats if f.get("acodec") not in {None, "none"} and f.get("vcodec") == "none"]
    if not audios:
        audios = combined
    if not video_pool:
        raise api_error(415, "video_unavailable", "No downloadable video format was found.")
    if any(f.get("has_drm") for f in formats) or info.get("has_drm"):
        raise api_error(415, "drm_unsupported", "DRM-protected media is not supported.")

    full_pool = [f for f in video_pool if int(f.get("height") or 0) <= 1080] or video_pool
    full_video = max(full_pool, key=lambda f: video_score(f, compatible=True))
    highest_video = max(video_pool, key=video_score)
    best_audio = max(audios, key=audio_score) if audios else None

    def option(video: dict) -> dict:
        height = int(video.get("height") or 1080)
        size = format_size(video, duration)
        if best_audio and best_audio is not video:
            size += format_size(best_audio, duration)
        if size <= 0:
            size = fallback_video_bytes(duration, height)
        return {
            "quote": video_quote(duration, height, size),
            "estimated_bytes": size,
            "height": height,
            "container": "mp4" if video.get("ext") == "mp4" else "mkv",
            "format_id": video.get("format_id"),
        }

    audio_size = format_size(best_audio, duration) if best_audio else 0
    if audio_size <= 0:
        audio_size = int(duration * 0.32 * 1_000_000 / 8)
    return {
        "duration_seconds": duration,
        "video": {"full_hd": option(full_video), "highest": option(highest_video)},
        "audio": {
            "highest": {
                "quote": audio_quote(duration, audio_size),
                "estimated_bytes": audio_size,
                "container": best_audio.get("ext", "m4a") if best_audio else "m4a",
            }
        },
    }


def image_asset(info: dict, position: int = 1) -> dict:
    size = int(info.get("filesize") or info.get("filesize_approx") or 5_000_000)
    return {
        "id": str(info.get("id") or f"image-{position}"),
        "kind": "image",
        "position": position,
        "width": info.get("width"),
        "height": info.get("height"),
        "size_bytes": size,
        "extension": info.get("ext") or "jpg",
    }


def image_options(assets: list[dict]) -> dict:
    images = [asset for asset in assets if asset["kind"] == "image"]
    size = sum(int(asset.get("size_bytes") or 0) for asset in images)
    return {"all": {"quote": images_quote(len(images), size), "estimated_bytes": size, "count": len(images)}}


def text_result(route: Route, info: dict, caption: str, engine: str = "yt-dlp") -> InspectionData:
    return InspectionData(
        canonical_url=route.canonical_url,
        platform=route.platform,
        engine=engine,
        media_type="text",
        title=clean_title(info.get("title") or caption.split("\n", 1)[0] or "Post text"),
        caption=caption,
        thumbnail=info.get("thumbnail"),
        duration_seconds=None,
        options={},
        assets=[],
    )


def playlist_options(entry: dict) -> dict:
    duration = float(entry.get("duration") or 0)
    if duration <= 0:
        raise ValueError("Playlist item has no duration")
    full_size = fallback_video_bytes(duration, 1080)
    highest_size = fallback_video_bytes(duration, 4320)
    audio_size = int(duration * 0.32 * 1_000_000 / 8)
    return {
        "duration_seconds": duration,
        "video": {
            "full_hd": {
                "quote": video_quote(duration, 1080, full_size),
                "estimated_bytes": full_size,
                "height": 1080,
                "container": "mp4",
            },
            "highest": {
                "quote": video_quote(duration, 4320, highest_size),
                "estimated_bytes": highest_size,
                "height": 4320,
                "container": "mkv",
            },
        },
        "audio": {
            "highest": {
                "quote": audio_quote(duration, audio_size),
                "estimated_bytes": audio_size,
                "container": "m4a",
            }
        },
    }


def normalize_playlist(info: dict, route: Route, entries: list[dict]) -> InspectionData:
    assets: list[dict] = []
    for position, entry in enumerate(entries[: get_settings().max_playlist_items], start=1):
        if not entry or entry.get("availability") in {"private", "subscriber_only", "needs_auth"}:
            continue
        try:
            options = playlist_options(entry)
        except ValueError:
            continue
        assets.append({
            "id": str(entry.get("id") or f"video-{position}"),
            "kind": "video",
            "position": position,
            "title": clean_title(entry.get("title") or f"Playlist item {position}"),
            "duration_seconds": options["duration_seconds"],
            "size_bytes": options["video"]["full_hd"]["estimated_bytes"],
            "options": options,
        })
    if not assets:
        raise api_error(415, "media_unavailable", "No public videos with a known duration were found in this playlist.")
    return InspectionData(
        canonical_url=route.canonical_url,
        platform="youtube",
        engine="yt-dlp",
        media_type="playlist",
        title=clean_title(info.get("title") or "YouTube playlist"),
        caption=caption_from(info),
        thumbnail=info.get("thumbnail"),
        duration_seconds=sum(asset["duration_seconds"] for asset in assets),
        options=assets[0]["options"],
        assets=assets,
    )


def normalize_ytdlp(info: dict, route: Route) -> InspectionData:
    entries = info.get("entries") or []
    if entries and route.content_hint == "playlist":
        return normalize_playlist(info, route, list(entries))
    if entries and route.platform != "instagram":
        raise api_error(415, "unsupported_content", "Playlists are not supported. Paste a single media URL.")
    if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming"}:
        raise api_error(415, "live_unsupported", "Live streams and premieres are not supported.")
    if info.get("availability") in {"private", "subscriber_only", "needs_auth"}:
        raise api_error(403, "private_unsupported", "Private or restricted media is not supported.")
    caption = caption_from(info)

    if entries:
        assets: list[dict] = []
        video_options: dict = {}
        for position, entry in enumerate(entries[: get_settings().max_carousel_items], start=1):
            if not entry:
                continue
            ext = str(entry.get("ext") or "").lower()
            if ext in IMAGE_EXTENSIONS or entry.get("vcodec") == "none" and not entry.get("duration"):
                assets.append(image_asset(entry, position))
            else:
                try:
                    options = build_video_options(entry)
                except Exception:
                    continue
                asset = {
                    "id": str(entry.get("id") or f"video-{position}"),
                    "kind": "video",
                    "position": position,
                    "duration_seconds": options["duration_seconds"],
                    "size_bytes": options["video"]["highest"]["estimated_bytes"],
                    "options": options,
                }
                assets.append(asset)
                video_options = video_options or options
        if not assets:
            if caption:
                return text_result(route, info, caption)
            raise api_error(415, "media_unavailable", "No supported media or post text was found in this post.")
        images = [asset for asset in assets if asset["kind"] == "image"]
        if images:
            video_options["images"] = image_options(images)
        media_type = "mixed" if images and video_options.get("video") else "image" if images else "video"
        return InspectionData(
            canonical_url=route.canonical_url,
            platform=route.platform,
            engine="gallery-dl" if images else "yt-dlp",
            media_type=media_type,
            title=clean_title(info.get("title")),
            caption=caption,
            thumbnail=info.get("thumbnail"),
            duration_seconds=video_options.get("duration_seconds"),
            options=video_options,
            assets=assets,
        )

    ext = str(info.get("ext") or "").lower()
    if ext in IMAGE_EXTENSIONS:
        assets = [image_asset(info)]
        return InspectionData(
            canonical_url=route.canonical_url,
            platform=route.platform,
            engine="gallery-dl",
            media_type="image",
            title=clean_title(info.get("title")),
            caption=caption,
            thumbnail=info.get("thumbnail"),
            duration_seconds=None,
            options={"images": image_options(assets)},
            assets=assets,
        )

    formats = info.get("formats") or []
    has_video = any(fmt.get("vcodec") not in {None, "none"} for fmt in formats)
    has_video = has_video or bool(info.get("url") and info.get("vcodec") not in {None, "none"})
    if not has_video:
        if caption:
            return text_result(route, info, caption)
        raise api_error(415, "media_unavailable", "No downloadable media or post text was found at this URL.")

    options = build_video_options(info)
    return InspectionData(
        canonical_url=route.canonical_url,
        platform=route.platform,
        engine="yt-dlp",
        media_type="video",
        title=clean_title(info.get("title")),
        caption=caption,
        thumbnail=info.get("thumbnail"),
        duration_seconds=float(options["duration_seconds"]),
        options=options,
        assets=[],
    )


def find_image_assets(value: Any) -> list[dict]:
    found: list[dict] = []
    if isinstance(value, dict):
        url = value.get("url")
        extension = str(value.get("extension") or value.get("ext") or "").lower()
        if url and extension in IMAGE_EXTENSIONS:
            found.append(image_asset({**value, "ext": extension}, len(found) + 1))
        for child in value.values():
            found.extend(find_image_assets(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(find_image_assets(child))
    return found


def find_gallery_caption(value: Any) -> str:
    candidates: list[str] = []

    def visit(item: Any) -> None:
        if isinstance(item, dict):
            for key in ("caption", "description", "content", "text"):
                text = clean_caption(item.get(key))
                if text:
                    candidates.append(text)
            for child in item.values():
                visit(child)
        elif isinstance(item, list):
            for child in item:
                visit(child)

    visit(value)
    return max(candidates, key=len) if candidates else ""


def inspect_gallery(route: Route) -> InspectionData:
    command = ["gallery-dl", "-j", route.canonical_url]
    if route.platform == "instagram" and get_settings().instagram_cookie_file:
        command.extend(["--cookies", get_settings().instagram_cookie_file])
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=90, check=True)
        payload = json.loads(result.stdout)
        assets = find_image_assets(payload)
        caption = find_gallery_caption(payload)
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
        raise api_error(422, "inspection_failed", "The platform could not inspect this public media URL.")
    if not assets:
        if caption:
            return text_result(route, {"title": "Instagram post text"}, caption, "gallery-dl")
        raise api_error(415, "images_unavailable", "No public images or post text were found at this URL.")
    for index, asset in enumerate(assets, start=1):
        asset["position"] = index
    return InspectionData(
        canonical_url=route.canonical_url,
        platform=route.platform,
        engine="gallery-dl",
        media_type="image",
        title="Instagram post images",
        caption=caption,
        thumbnail=None,
        duration_seconds=None,
        options={"images": image_options(assets)},
        assets=assets,
    )


def inspect_real(route: Route) -> InspectionData:
    import yt_dlp

    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": route.content_hint != "playlist",
        "playlistend": get_settings().max_playlist_items,
        "skip_download": True,
        "socket_timeout": 20,
        "retries": 2,
        "extract_flat": "in_playlist" if route.content_hint == "playlist" else False,
        "ignore_no_formats_error": True,
        "cachedir": False,
    }
    if route.platform == "instagram" and get_settings().instagram_cookie_file:
        options["cookiefile"] = get_settings().instagram_cookie_file
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(route.canonical_url, download=False)
        return normalize_ytdlp(info, route)
    except HTTPException:
        raise
    except Exception:
        if route.platform == "instagram" and route.content_hint == "post":
            return inspect_gallery(route)
        raise api_error(422, "inspection_failed", "The platform could not inspect this public media URL.")



def inspect_url(raw_url: str) -> InspectionData:
    route = detect_route(raw_url)
    return inspect_real(route)
