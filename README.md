# Latch

Latch is an open-source, self-hosted downloader for public, non-DRM media. It supports YouTube, TikTok, Instagram, Facebook, X/Twitter, Douyin, and XiaoHongShu routes, with Full HD and highest-quality video, original-quality audio, selectable YouTube playlists, Instagram image selections, captions, fixed credit quotes, and temporary downloads.

The application always uses real extractors. There is no runtime mock adapter. Deterministic fixtures exist only in the test suite and are never evidence that a live platform or CDN is accessible.

## Stack

- Next.js 16, React 19, and TypeScript
- FastAPI, SQLAlchemy, Alembic, and PostgreSQL
- Python RQ workers with yt-dlp, gallery-dl, and FFmpeg
- Redis and RustFS (S3-compatible storage), with optional Caddy TLS
- Resend verification email, optional generic SMTP, self-hosted ALTCHA, optional Turnstile
- Optional Google AdSense placements, disabled with no third-party requests by default

Only download media you own or have permission to save. Private, paid, DRM-protected, and live content are not supported. Public YouTube playlists support up to 25 selected videos per job; multiple items are delivered as a ZIP. Platform extractors and anonymous-access rules change frequently.

## Quick start with Docker

Requirements: Docker with the Compose plugin. The bundled local environment starts PostgreSQL, Redis, RustFS, the API, worker, sweeper, and web app. The web app listens on `127.0.0.1:8080` by default; Caddy is optional.

```bash
git clone https://github.com/maplerichie/latch.git latch
cd latch
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Open **http://localhost:8080**. The local example uses real platform requests, development-only email verification tokens, and no ads or CAPTCHA. Change the local-only database and object-store credentials for anything shared or reachable by other people.

Stop the stack with `docker compose down`. Add `--volumes` only when you intentionally want to delete its database and object data.

## Native development

Requirements: Python 3.12, Node.js 22 or newer, and FFmpeg.

```bash
python3 -m venv .venv
.venv/bin/pip install -e 'apps/api[test]'
npm install
cp .env.example .env
PYTHONPATH=apps/api:apps/worker .venv/bin/uvicorn app.main:app --port 8000
```

In another terminal:

```bash
npm run dev
```

Open `http://localhost:3000`. `API_INTERNAL_URL` controls the web app's API proxy target. Development registration completes verification automatically; production never exposes verification tokens.

## Production deployment

1. Point a public DNS hostname at a VPS with Docker. The recommended starting point for the configured media limits is 4 vCPU, 8 GB RAM, 500 GB NVMe, and 1 Gbps networking; benchmark before choosing a smaller host.
2. Copy `.env.production.example` to `.env` and replace every secret and example hostname.
3. Configure a verified Resend sender and `RESEND_API_KEY`, or configure generic SMTP as a fallback.
4. Keep `CAPTCHA_PROVIDER=altcha` and generate independent ALTCHA secrets, or select Turnstile and configure both public and secret keys.
5. Set `PUBLIC_ORIGIN`, `DOMAIN`, and `COOKIE_SECURE=true`, then start Compose.

Generate secrets locally, for example:

```bash
openssl rand -hex 32
docker compose up --build -d
docker compose ps
docker compose logs api worker --tail=100
```

### Nginx Proxy Manager

Caddy is disabled by default, so Latch does not compete with Nginx Proxy Manager for ports 80 or 443. Start the normal stack with `docker compose up --build -d`.

If Nginx Proxy Manager runs directly on the VPS, keep `WEB_BIND=127.0.0.1:8080` and forward the proxy host to `http://127.0.0.1:8080`. If it runs in Docker, set `WEB_BIND=0.0.0.0:8080`, recreate the web service, and forward to the VPS private IP or Docker host gateway on port 8080; `localhost` inside the Nginx Proxy Manager container refers to that container, not Latch. Restrict public access to port 8080 with the host firewall so traffic must pass through Nginx Proxy Manager.

Set `PUBLIC_ORIGIN=https://your-domain` and `COOKIE_SECURE=true`, configure the domain and TLS certificate in Nginx Proxy Manager, and rebuild after changing the public origin. Do not start the `caddy` profile.

To use Latch's built-in Caddy TLS instead, do not run another reverse proxy on the same ports and start with `docker compose --profile caddy up --build -d`.

With the optional Caddy profile, Caddy requests TLS certificates when `DOMAIN` is a public hostname with working DNS and reachable ports 80/443. Production startup fails closed for weak application secrets, exposed development tokens, missing email configuration, an invalid sender, or incomplete CAPTCHA/AdSense settings.

PostgreSQL and RustFS use named volumes. Back up PostgreSQL and test restoration before launch. Downloaded objects expire after 60 minutes and are intentionally temporary. See `docs/operations.md` for operations and `compose.instagram.yml` for the optional worker-only Instagram cookie mount. Never commit cookies, passwords, API keys, or `.env`.

### Capacity and recovery

Jobs persist estimated transfer bytes, duration, attempts, and heartbeat timestamps. Admission enforces configurable scratch-space watermarks and heavy-job concurrency. Workers heartbeat independently of downloader callbacks, cancel gallery-dl process groups, and requeue stale jobs up to `WORKER_MAX_ATTEMPTS` before failing and releasing the reservation.

Playlist quotes, duration, and estimated transfer are aggregated across selected items before the same admission and 3-hour/60 GB job limits are enforced. `MAX_PLAYLIST_ITEMS` defaults to 25.

Tune `MIN_FREE_DISK_BYTES`, `SCRATCH_RESERVE_MULTIPLIER`, `MAX_ACTIVE_JOBS`, `MAX_PLAYLIST_ITEMS`, `HEAVY_JOB_BYTES`, and `HEAVY_JOB_SECONDS` from worst-case measurements. Run enough worker replicas for the configured concurrency, and verify recovery with a real PostgreSQL restart/crash test before launch.

### Optional advertising

Set `ADS_PROVIDER=adsense`, a public `ADSENSE_CLIENT_ID`, and all four slot IDs:

- `ADS_SLOT_HOME`: below the supported-platform list
- `ADS_SLOT_DOWNLOAD`: below the download workspace
- `ADS_SLOT_PROCESSING`: download and redownload processing states
- `ADS_SLOT_HISTORY`: account download history

With `ADS_PROVIDER=none`, Latch renders no ad containers and loads no advertising scripts. AdSense publisher approval, consent/CMP requirements, privacy disclosures, and placement-policy compliance remain the operator's responsibility. Advertising failures must not block downloads.

### Search and machine discovery

The web build uses `PUBLIC_ORIGIN` for canonical URLs, Open Graph/Twitter metadata, `robots.txt`, `sitemap.xml`, structured WebApplication/FAQ data, and `/llms.txt`. Rebuild the web image after changing the public origin. `/dash`, `/verify`, and API routes are excluded from crawling. These are technical discovery fundamentals, not a guarantee of search ranking or citation by answer engines.
## Administrator operations

The role-protected `/dash` control room includes account controls, credit adjustments, job triage, audit history, usage metrics, retained-output size, filesystem used/free space, and service indicators. Local storage reports its storage filesystem; S3 mode reports scratch filesystem capacity because S3-compatible APIs do not expose remote bucket capacity. Create or promote an administrator interactively:

```bash
docker compose exec api python /app/apps/api/scripts/create_admin.py --email admin@example.com
```

The command hashes the password with Argon2id and does not store it in source. Do not put administrator credentials in shell history or test fixtures.

## Validation

```bash
PYTHONPATH=apps/api:apps/worker .venv/bin/pytest apps/api/tests
npm run typecheck
npm run build
npm test
```

`npm test` starts an isolated API on port 8011 and web server on port 3001. Test-only fixtures replace network extraction at the API/worker boundary; the shipped application has no fixture mode. Install Chromium once with `npx playwright install chromium`. Set `PLAYWRIGHT_ADMIN_EMAIL` and `PLAYWRIGHT_ADMIN_PASSWORD` only in the environment to include the admin browser test.

Run real platform checks separately with media you are permitted to use:

```bash
PYTHONPATH=apps/api:apps/worker .venv/bin/python apps/api/scripts/smoke.py \
  --url 'https://www.youtube.com/watch?v=aqz-KE-bpKQ' --mode audio
```

Real inspection and real file download are different launch gates. A passing UI or fixture test proves neither. Record upstream blocks and HTTP failures honestly.

### Known live-extraction limitations

A real Instagram Reel previously downloaded successfully. Real YouTube audio and video transfers succeeded, including the reported 344-second 1080p video `Mr84atr2SEU` and the 225-second 1080p video `eaedq1Jl2fc`; independent `ffprobe` confirmed AV1/AAC MP4 output. A two-item Blender playlist also produced a valid ZIP with two playable MP4s. Other items can still receive upstream HTTP 403 errors and release their reservations correctly. TikTok reported an IP block; the tested Facebook and X fixtures were not anonymously downloadable. Douyin, XiaoHongShu, Instagram Stories/carousels, text-only X extraction, and large-media benchmarks still require live verification. XiaoHongShu image-note carousel downloading is not implemented.

## API contracts

Regenerate TypeScript contracts after changing API schemas:

```bash
npm run generate:api
```

## License

MIT. See `LICENSE`. Third-party platforms, media, libraries, and advertising services retain their own terms and licenses.
