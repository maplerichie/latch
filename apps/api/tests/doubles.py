import base64
import subprocess
import time
from pathlib import Path

from app.models import DownloadJob
from app.services.inspector import InspectionData, image_asset, image_options, text_result
from app.services.pricing import audio_quote, video_quote
from app.services.urls import Route, detect_route
from worker import make_zip, safe_filename


def inspection_fixture(raw_url: str) -> InspectionData:
    route = detect_route(raw_url)
    if route.platform == "x" and route.canonical_url.endswith("/text-only"):
        return text_result(
            route,
            {"title": "A text-only post"},
            "The first line is selectable.\n\nThe second paragraph stays intact and can be copied in one click.",
        )
    if route.platform == "instagram" and route.content_hint == "post":
        assets = [image_asset({"id": f"sample-{i}", "ext": "jpg", "filesize": 5_000_000}, i) for i in range(1, 11)]
        return InspectionData(
            canonical_url=route.canonical_url,
            platform=route.platform,
            engine="gallery-dl",
            media_type="image",
            title="A study in light and movement",
            caption="A study in light and movement\n\nTen frames from an afternoon walk.",
            thumbnail=None,
            duration_seconds=None,
            options={"images": image_options(assets)},
            assets=assets,
        )
    if route.content_hint == "playlist":
        assets = []
        for index, duration in enumerate((60.0, 120.0, 180.0), start=1):
            options = {
                "duration_seconds": duration,
                "video": {
                    "full_hd": {"quote": video_quote(duration, 1080, 40_000_000), "estimated_bytes": 40_000_000, "height": 1080, "container": "mp4"},
                    "highest": {"quote": video_quote(duration, 2160, 80_000_000), "estimated_bytes": 80_000_000, "height": 2160, "container": "mp4"},
                },
                "audio": {"highest": {"quote": audio_quote(duration, 2_000_000), "estimated_bytes": 2_000_000, "container": "m4a"}},
            }
            assets.append({
                "id": f"playlist-{index}",
                "kind": "video",
                "position": index,
                "title": f"Open movie fixture {index}",
                "duration_seconds": duration,
                "size_bytes": 40_000_000,
                "options": options,
            })
        return InspectionData(
            canonical_url=route.canonical_url,
            platform=route.platform,
            engine="yt-dlp",
            media_type="playlist",
            title="Open movie playlist fixture",
            caption="Three public-domain movie fixtures.",
            thumbnail=None,
            duration_seconds=360.0,
            options=assets[0]["options"],
            assets=assets,
        )
    duration = 600.0
    options = {
        "duration_seconds": duration,
        "video": {
            "full_hd": {"quote": video_quote(duration, 1080, 600_000_000), "estimated_bytes": 600_000_000, "height": 1080, "container": "mp4"},
            "highest": {"quote": video_quote(duration, 2160, 3_000_000_000), "estimated_bytes": 3_000_000_000, "height": 2160, "container": "mp4"},
        },
        "audio": {"highest": {"quote": audio_quote(duration, 24_000_000), "estimated_bytes": 24_000_000, "container": "m4a"}},
    }
    return InspectionData(
        canonical_url=route.canonical_url,
        platform=route.platform,
        engine="yt-dlp",
        media_type="video",
        title="Big Buck Bunny — open movie fixture",
        caption="Big Buck Bunny is an open movie fixture.\n\nThis caption is selectable and ready to copy.",
        thumbnail="https://upload.wikimedia.org/wikipedia/commons/c/c5/Big_buck_bunny_poster_big.jpg",
        duration_seconds=duration,
        options=options,
        assets=[],
    )


def download_video_fixture(job: DownloadJob, directory: Path, selected_assets: list[dict]) -> Path:
    time.sleep(0.1)
    output = directory / ("latch-fixture.m4a" if job.mode == "audio" else "latch-fixture.mp4")
    if job.mode == "audio":
        command = [
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:a", "aac", "-y", str(output),
        ]
    else:
        command = [
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x3157d5:s=640x360:d=1",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-y", str(output),
        ]
    subprocess.run(command, check=True, timeout=30, capture_output=True)
    if len(selected_assets) > 1:
        payload = output.read_bytes()
        paths = []
        for index, asset in enumerate(selected_assets, start=1):
            path = directory / f"{index:02d}-{safe_filename(str(asset.get('label') or asset['id']))}{output.suffix}"
            path.write_bytes(payload)
            paths.append(path)
        output.unlink()
        return make_zip(paths, directory, "latch-playlist.zip")
    return output


def download_gallery_fixture(job: DownloadJob, directory: Path, selected_assets: list[dict]) -> Path:
    selected = selected_assets or [{"id": "image-1", "extension": "png"}]
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    paths = []
    for index, asset in enumerate(selected, start=1):
        path = directory / f"{index:02d}-{safe_filename(str(asset['id']))}.png"
        path.write_bytes(png)
        paths.append(path)
    return paths[0] if len(paths) == 1 else make_zip(paths, directory)
