import pytest
from fastapi import HTTPException

from app.services.inspector import normalize_ytdlp
from app.services.urls import detect_route


def video_info():
    return {
        "id": "fixture",
        "title": "Format fixture",
        "duration": 600,
        "thumbnail": "https://example.com/thumb.jpg",
        "formats": [
            {"format_id": "720-mp4", "ext": "mp4", "vcodec": "avc1.123", "acodec": "none", "height": 720, "tbr": 2000, "filesize": 100_000_000},
            {"format_id": "1080-webm", "ext": "webm", "vcodec": "vp9", "acodec": "none", "height": 1080, "tbr": 4000, "filesize": 300_000_000},
            {"format_id": "1080-mp4", "ext": "mp4", "protocol": "https", "vcodec": "avc1.123", "acodec": "none", "height": 1080, "tbr": 4500, "filesize": 330_000_000},
            {"format_id": "1080-hls", "ext": "mp4", "protocol": "m3u8_native", "vcodec": "avc1.123", "acodec": "none", "height": 1080, "tbr": 9000, "filesize": 660_000_000},
            {"format_id": "2160-webm", "ext": "webm", "vcodec": "vp9", "acodec": "none", "height": 2160, "tbr": 18000, "filesize": 1_350_000_000},
            {"format_id": "audio", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 128, "filesize": 12_000_000},
        ],
    }


def test_full_hd_prefers_highest_resolution_then_compatibility():
    result = normalize_ytdlp(video_info(), detect_route("https://youtu.be/fixture"))
    assert result.options["video"]["full_hd"]["format_id"] == "1080-mp4"
    assert result.options["video"]["full_hd"]["height"] == 1080
    assert result.options["video"]["full_hd"]["container"] == "mp4"
    assert result.options["video"]["highest"]["format_id"] == "2160-webm"
    assert result.options["audio"]["highest"]["container"] == "m4a"


def test_playlist_normalizes_bounded_video_assets():
    entries = [
        {"id": f"video-{index}", "title": f"Playlist video {index}", "duration": 60 * index, "formats": video_info()["formats"]}
        for index in range(1, 4)
    ]
    result = normalize_ytdlp(
        {"id": "PLfixture", "title": "Public playlist", "description": "Three videos", "entries": entries},
        detect_route("https://www.youtube.com/playlist?list=PLfixture"),
    )
    assert result.media_type == "playlist"
    assert result.duration_seconds == 360
    assert [asset["position"] for asset in result.assets] == [1, 2, 3]
    assert result.assets[1]["title"] == "Playlist video 2"
    assert result.options["video"]["full_hd"]["container"] == "mp4"

def test_caption_preserves_line_breaks():
    info = {**video_info(), "description": "First line\r\nSecond line  \n\nThird line"}
    result = normalize_ytdlp(info, detect_route("https://youtu.be/fixture"))
    assert result.caption == "First line\nSecond line\n\nThird line"


def test_text_only_post_returns_copyable_content_without_options():
    result = normalize_ytdlp(
        {"id": "text", "title": "Text title", "description": "First paragraph\n\nSecond paragraph", "formats": []},
        detect_route("https://x.com/creator/status/123456"),
    )
    assert result.media_type == "text"
    assert result.caption == "First paragraph\n\nSecond paragraph"
    assert result.options == {}
    assert result.assets == []


def test_empty_post_without_media_or_text_is_rejected():
    with pytest.raises(HTTPException) as error:
        normalize_ytdlp({"id": "empty", "formats": []}, detect_route("https://x.com/creator/status/123456"))
    assert error.value.status_code == 415


def test_image_post_has_only_image_mode():
    result = normalize_ytdlp(
        {"id": "image", "title": "Still", "ext": "jpg", "url": "https://example.com/image.jpg", "filesize": 2_000_000},
        detect_route("https://www.instagram.com/p/image/"),
    )
    assert result.engine == "gallery-dl"
    assert result.media_type == "image"
    assert list(result.options) == ["images"]
    assert result.assets[0]["size_bytes"] == 2_000_000


def test_private_and_live_media_are_rejected():
    with pytest.raises(HTTPException) as private:
        normalize_ytdlp({**video_info(), "availability": "private"}, detect_route("https://youtu.be/fixture"))
    assert private.value.status_code == 403
    with pytest.raises(HTTPException) as live:
        normalize_ytdlp({**video_info(), "is_live": True}, detect_route("https://youtu.be/fixture"))
    assert live.value.status_code == 415


def test_missing_duration_is_probed(monkeypatch):
    from app.services import inspector

    info = video_info()
    info["duration"] = None
    monkeypatch.setattr(inspector, "probe_duration", lambda value: 4.966667)
    result = inspector.normalize_ytdlp(info, detect_route("https://www.instagram.com/reel/fixture/"))
    assert result.duration_seconds == 4.966667


def test_drm_media_is_rejected():
    info = video_info()
    info["has_drm"] = True
    with pytest.raises(HTTPException) as error:
        normalize_ytdlp(info, detect_route("https://youtu.be/fixture"))
    assert error.value.status_code == 415
