import { siteOrigin } from "@/lib/site";

const document = `# Latch

> Latch is a self-hosted web application for downloading public social media that the user owns or has permission to save. It inspects a submitted URL, presents available formats and a fixed credit quote, processes the media asynchronously, and keeps completed files for 60 minutes.

Canonical site: ${siteOrigin}
Source code: https://github.com/maplerichie/latch
Sitemap: ${siteOrigin}/sitemap.xml
Terms: ${siteOrigin}/legal/terms
Privacy: ${siteOrigin}/legal/privacy
Copyright: ${siteOrigin}/legal/copyright

## Supported inputs

- YouTube: videos, Shorts, audio, and public playlists. Select up to 25 playlist videos per job. Multiple selected items are delivered in a ZIP archive. Auto-generated RD radio playlists and live streams are rejected.
- TikTok: public videos and audio.
- Instagram: Reels, videos, image posts and carousels. Story access can require an operator-provided account cookie.
- Facebook: public videos, Reels, and audio.
- X / Twitter: public videos, audio, and copyable text-only posts.
- Douyin: public videos and audio.
- XiaoHongShu: public videos and audio.

Upstream availability and platform restrictions apply. Private, paid, DRM-protected, live, unavailable, and excessively large content is not supported. Jobs have aggregate limits of three hours and 60 GB of estimated source transfer.

## Workflow

1. Paste a supported public URL.
2. Inspect the media without starting a download.
3. Choose video, audio, images, quality, and any playlist items.
4. Sign in with a verified account. New accounts receive a one-time development grant of 450 credits.
5. The displayed fixed quote is reserved when the job starts, captured only when output is ready, and released if processing fails.
6. Download the resulting media file or ZIP within 60 minutes.

## Public endpoints

- GET /api/health: liveness information.
- GET /api/health/ready: database, queue, storage, and configuration readiness.
- GET /api/config: public CAPTCHA and advertising configuration.
- POST /api/inspections: inspect a JSON body containing a public url. Inspections expire after one hour.
- POST /api/auth/register: create an account. Verification and CAPTCHA requirements depend on deployment configuration.
- POST /api/auth/login: create a session.
- GET /api/jobs: list the authenticated user's jobs.
- GET /api/jobs/{job_id}: read job status.
- GET /api/jobs/{job_id}/download: download a ready, unexpired file.
- GET /api/credits: read the authenticated user's credit balance and ledger.

## Operational notes

The application uses Next.js, FastAPI, PostgreSQL, Redis/RQ, yt-dlp, gallery-dl, FFmpeg, and S3-compatible object storage. Docker Compose is the standard deployment path. Real extractors are always used at runtime; deterministic doubles exist only in the test suite.
`;

export function GET() {
  return new Response(document, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
