from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.errors import api_error


@dataclass(frozen=True)
class Route:
    platform: str
    engine: str
    canonical_url: str
    content_hint: str


HOSTS = {
    "youtube.com": "youtube",
    "youtu.be": "youtube",
    "tiktok.com": "tiktok",
    "instagram.com": "instagram",
    "facebook.com": "facebook",
    "fb.watch": "facebook",
    "x.com": "x",
    "twitter.com": "x",
    "douyin.com": "douyin",
    "xiaohongshu.com": "xiaohongshu",
}


def host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith(f".{domain}")


def detect_route(raw_url: str) -> Route:
    try:
        parsed = urlsplit(raw_url.strip())
        port = parsed.port
    except ValueError:
        raise api_error(400, "invalid_url", "Enter a valid media URL.")
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise api_error(400, "invalid_url", "Enter an HTTP or HTTPS media URL.")
    if parsed.username or parsed.password or port not in {None, 80, 443}:
        raise api_error(400, "invalid_url", "This URL is not supported.")
    host = parsed.hostname.lower().rstrip(".")
    platform = next((name for domain, name in HOSTS.items() if host_matches(host, domain)), None)
    if not platform:
        raise api_error(415, "unsupported_platform", "Paste a YouTube, TikTok, Instagram, Facebook, X, Douyin, or XiaoHongShu link.")

    path = parsed.path.rstrip("/") or "/"
    lowered = path.lower()
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    hint = "video"
    engine = "yt-dlp"

    if platform == "youtube":
        if lowered.startswith("/live/"):
            raise api_error(415, "live_unsupported", "Live streams and premieres are not supported.")
        if "list" in query or lowered == "/playlist":
            playlist_id = query.get("list", "").strip()
            if not playlist_id or playlist_id.startswith("RD"):
                raise api_error(415, "unsupported_content", "This YouTube playlist is not a bounded public playlist.")
            valid = True
            hint = "playlist"
        elif host == "youtu.be":
            valid = len(path) > 1
        else:
            valid = lowered in {"/watch"} or lowered.startswith(("/shorts/", "/embed/"))
    elif platform == "tiktok":
        valid = host == "vm.tiktok.com" or host == "vt.tiktok.com" or "/video/" in lowered or lowered.startswith("/t/")
    elif platform == "instagram":
        valid = lowered.startswith(("/p/", "/reel/", "/reels/", "/stories/"))
        if lowered.startswith("/p/"):
            hint = "post"
            engine = "gallery-dl"
        elif lowered.startswith("/stories/"):
            hint = "story"
    elif platform == "facebook":
        valid = host == "fb.watch" or any(part in lowered for part in ("/watch", "/reel", "/videos/", "/video.php"))
    elif platform == "douyin":
        valid = lowered.startswith("/video/") and len(path.split("/")[-1]) > 0
    elif platform == "xiaohongshu":
        valid = lowered.startswith(("/explore/", "/discovery/item/")) and len(path.split("/")[-1]) > 0
    else:
        valid = "/status/" in lowered

    if not valid:
        raise api_error(415, "unsupported_url", "This link does not point to a supported media item.")

    tracking = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "igsh", "si", "feature"}
    clean_query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True) if key not in tracking]
    canonical_host = f"www.{platform}.com" if platform in {"douyin", "xiaohongshu"} else parsed.netloc.lower()
    if hint == "playlist":
        path = "/playlist"
        clean_query = [("list", query["list"].strip())]
    canonical = urlunsplit(("https", canonical_host, path, urlencode(clean_query), ""))
    return Route(platform=platform, engine=engine, canonical_url=canonical, content_hint=hint)
