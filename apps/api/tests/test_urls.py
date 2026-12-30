import pytest
from fastapi import HTTPException

from app.services.urls import detect_route


@pytest.mark.parametrize(
    ("url", "platform"),
    [
        ("https://www.youtube.com/watch?v=aqz-KE-bpKQ", "youtube"),
        ("https://youtu.be/aqz-KE-bpKQ", "youtube"),
        ("https://www.youtube.com/shorts/aqz-KE-bpKQ", "youtube"),
        ("https://www.tiktok.com/@creator/video/123456", "tiktok"),
        ("https://www.instagram.com/reel/ABC123/", "instagram"),
        ("https://www.instagram.com/stories/creator/123456/", "instagram"),
        ("https://www.instagram.com/p/ABC123/", "instagram"),
        ("https://www.facebook.com/watch/?v=123456", "facebook"),
        ("https://www.facebook.com/video.php?v=123456", "facebook"),
        ("https://fb.watch/abc123/", "facebook"),
        ("https://x.com/creator/status/123456", "x"),
        ("https://twitter.com/creator/status/123456", "x"),
        ("https://www.douyin.com/video/7312345678901234567", "douyin"),
        ("https://douyin.com/video/7312345678901234567", "douyin"),
        ("https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9", "xiaohongshu"),
        ("https://xiaohongshu.com/discovery/item/674051740000000007027a15", "xiaohongshu"),
    ],
)
def test_supported_platform_routing(url, platform):
    route = detect_route(url)
    assert route.platform == platform
    assert route.canonical_url.startswith("https://")


def test_youtube_playlist_urls_are_canonicalized():
    route = detect_route("https://www.youtube.com/watch?v=aqz-KE-bpKQ&list=PLfixture123&utm_source=share")
    assert route.content_hint == "playlist"
    assert route.canonical_url == "https://www.youtube.com/playlist?list=PLfixture123"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist",
        "https://www.youtube.com/playlist?list=RDaqz-KE-bpKQ",
        "https://www.youtube.com/watch?v=aqz-KE-bpKQ&list=RDMM",
    ],
)
def test_rejects_empty_or_radio_playlists(url):
    with pytest.raises(HTTPException):
        detect_route(url)

def test_xiaohongshu_canonical_url_keeps_access_token():
    route = detect_route("https://xiaohongshu.com/explore/abcdef123456?utm_source=share&xsec_token=fixture-token")
    assert route.canonical_url == "https://www.xiaohongshu.com/explore/abcdef123456?xsec_token=fixture-token"


def test_instagram_post_routes_to_gallery():
    assert detect_route("https://www.instagram.com/p/ABC123/").engine == "gallery-dl"


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "https://example.com/watch?v=abc",
        "https://www.youtube.com/live/abc",
        "https://user:pass@youtube.com/watch?v=abc",
        "https://www.instagram.com/creator/",
    ],
)
def test_rejects_unsafe_or_unsupported_urls(url):
    with pytest.raises(HTTPException):
        detect_route(url)
