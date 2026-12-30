# Operations and capacity

## Initial resource envelope

Routine video jobs download source streams and use FFmpeg stream-copy merge/remux. They do not re-encode. Network transfer, temporary disk, and worker occupancy therefore dominate cost; unusually high CPU should be investigated rather than assumed.

Start with at least 4 vCPU, 8 GB RAM, 500 GB NVMe, and 1 Gbps networking for the documented 3-hour/60 GB limits. Merging separate streams can require roughly 2.2 times the final output size in scratch. A 54 GB 4K output can therefore need about 130 GB at peak. Retained completed files consume additional object-storage space until expiry.

Playlist selections are deduplicated, quoted in aggregate, and checked against the same duration, transfer, scratch, and concurrency limits before reservation. `MAX_PLAYLIST_ITEMS` bounds flat inspection and defaults to 25. Multi-item output is a ZIP; ffprobe or otherwise inspect every archived item during live validation.

The Compose worker runs one job at a time by default. This is a conservative single-VPS starting point. Increase light-job concurrency only after measurement, and keep at most one job over 10 GB or 30 minutes. Admission must account for existing scratch and retained output; stop accepting heavy work before the disk reaches its safety watermark.

## Benchmark rollout

Use public or licensed media that represents each mode and duration bucket: 10 minutes, 1 hour, and 3 hours; 1080p, 1440p, 4K, and where relevant 8K; original audio; and single/multiple images.

1. Run one 30–60 second pilot to confirm that metadata and media streams are accessible.
2. Use `apps/api/scripts/smoke.py` for one job at a time. Record wall time, process CPU, peak RSS, output bytes, quote, and final available/reserved credits.
3. Add external host metrics for ingress bytes, scratch high-water mark, object-storage bytes, and FFmpeg child CPU/RSS; process-local smoke metrics do not capture every child or network counter.
4. Measure worst-case and p95 behavior, not only averages. Include the first request and cold container startup when sizing user-facing latency.
5. Calibrate the pricing coefficients and 450-credit signup grant from measured cost and abuse budget. Existing ledger entries are immutable and must never be repriced.
6. Repeat smoke tests after every yt-dlp or gallery-dl upgrade. Pin a known-good version only after its smoke matrix passes.

A successful deterministic browser or API test proves product behavior, not live platform access. The runtime always uses real extractors; test doubles exist only in the test suites. A successful inspection also does not prove that the media CDN will permit download; exercise both stages independently.

## Production launch gates

The current resource envelope is a sizing hypothesis, not a completed large-media benchmark. Run the duration/resolution matrix before exposing the 3-hour and 60 GB limits to public traffic.

The API checks scratch free space before reservation and enforces the configured active-job and heavy-job limits. The worker repeats admission before starting an attempt and temporarily defers jobs when capacity is unavailable. Active jobs heartbeat independently; the sweeper requeues stale attempts up to `WORKER_MAX_ATTEMPTS`, then releases credits with `worker_interrupted`. A forced `SIGKILL` test on PostgreSQL/RQ verified requeue, attempt increment, successful completion, and a valid download on the next attempt. Test this again after material worker or queue changes.

Live verification remains incomplete. Short real YouTube inspection, audio download, and video download succeeded, and independent `ffprobe` checks confirmed valid Opus and MP4 outputs. The reported 344-second `Mr84atr2SEU` Full HD job completed after direct HTTPS format preference was added; `ffprobe` confirmed 1920×1080 AV1 video and AAC audio. The 225-second `eaedq1Jl2fc` Full HD job also completed through the real stack; its 16,270,237-byte MP4 contained 1920×1080 AV1 video and AAC audio. A second real browser submission of the same URL completed as job `3700b31d-5e32-48d7-9f31-52e4da3b4d3d` with the correct 3-credit quote and ready MP4 output. The direct-web signed-download route returned HTTP 200, `video/mp4`, and all 16,270,237 bytes; a subsequent visible Download file click completed without leaving the ready page or opening a 404. A two-item Blender playlist also produced a valid 68,457,179-byte ZIP containing two playable AV1/AAC MP4s. A different playlist pair received an upstream HTTP 403 and released its reservation, so these successes must not be generalized to every item or media size. A real Instagram Reel succeeded earlier. TikTok, Facebook, and X were blocked or returned upstream errors from the validation network. Instagram Stories and image carousels, text-only X extraction, Douyin, and XiaoHongShu have not been live-verified. XiaoHongShu video and caption routes exist, but image-note carousel downloading is not implemented. Do not advertise guaranteed availability for any extractor without a passing inspection-and-download smoke test from the production VPS.

## Reverse proxy

The web service binds to `WEB_BIND` (default `127.0.0.1:8080`) and Caddy is behind the optional `caddy` profile. With or without Caddy, `/latch-downloads/*` streams signed RustFS responses through the web service while preserving the public host and S3 RFC 3986 query encoding; account cookies are not forwarded to object storage. Nginx Proxy Manager can therefore own ports 80/443 without a Caddy conflict. When Nginx Proxy Manager runs in Docker, use a reachable host address or shared Docker network rather than its own loopback address, bind the web port as needed, and firewall direct public access to that port. Keep `PUBLIC_ORIGIN` and `COOKIE_SECURE` aligned with the public HTTPS URL.

## Administrator operations

Provision administrators only through `apps/api/scripts/create_admin.py` in the trusted API container. The CLI verifies the account and grants signup credits idempotently. It can also promote an existing user and reset that user's password, so protect its invocation like any other production credential operation.

`/dash` and `/api/admin/*` require a verified, non-suspended session whose `users.is_superuser` flag is true. The dashboard provides 7/30/90-day statistics, account filtering and details, credit adjustments, account lifecycle controls, job triage, administrative audit history, retained-output bytes, and filesystem capacity. Local storage reports the storage filesystem; S3 mode reports the scratch filesystem because S3-compatible APIs do not expose remote bucket capacity. Retained-output bytes come from media records, while disk used/free bytes come from the live filesystem. This is a single full-access administrator role, not granular team or invitation management.

Adjustments lock the credit-account row, reject a balance that would make available credits negative, and create an `adjustment` ledger entry containing the reason and acting administrator. They do not alter historical reservation/capture operations. Account actions lock their target; suspension and demotion also serialize superuser changes to protect the last active administrator. Suspension revokes sessions and releases reservations for cancellable jobs. Manual verification grants the normal signup credits once.

Job search matches full or partial job IDs, canonical source URLs, titles, and account emails. Every row opens a details dialog with the full ID, source, progress, timestamps, output size, reserved credits, and safe error code. Source URLs are operator-sensitive diagnostics and are not signed download URLs.

Administrator cancellation is limited to queued and downloading jobs. Job and worker transitions use row locks so cancellation cannot race final capture into a false refund or overwritten terminal state. The audit entry records the actual released amount, not merely the original quote. The worker polls cancellation while either extractor runs. yt-dlp observes it through progress hooks; gallery-dl runs in its own process group and is terminated with SIGTERM, escalating to SIGKILL if needed. Processing and uploading jobs cannot be cancelled through this API.

Audit records are append-only through the application API, but they are not tamper-evident or externally immutable. Direct database access can still change them, and deleting users clears actor/target foreign keys. Export signed audit snapshots and preserve identity snapshots before adding account deletion or using this log for compliance-grade evidence.

Stack health is a live application-level check of PostgreSQL, Redis/RQ, connected workers, and object storage. Queue depth and usage trends are operational indicators, not replacements for host CPU, memory, disk, network, backup, and queue-age alerts. Job counts are grouped by job creation time; captured and released credits are grouped by ledger time. A cross-period job can therefore contribute credits on a different day from its creation.

The account page currently computes per-account aggregates for each displayed row, and the overview scans period jobs and ledger rows in Python. Replace these with SQL aggregates before operating with large account or job histories. Offset pagination is suitable for the current administration scale, not a high-churn infinite feed.
A missing worker is shown as degraded; Redis or storage failures are shown as unavailable without exposing credentials or raw exception details.

## Failure handling

- `inspection_failed`: the extractor could not read the public metadata. No credits are reserved.
- `insufficient_credits`: no job is created and no balance changes.
- `download_failed`: the source, processing, or storage failed. The full reservation is released.
- `output_too_large`: the actual byte ceiling was reached. The reservation is released and scratch is removed.
- `cancelled_by_user`: cancellation observed before processing. The reservation is released.
- `cancelled_by_admin`: an administrator cancelled a queued/downloading job. The actual released amount is audited.
- `account_suspended`: a queued/downloading job was cancelled during account suspension. Its reservation was released.
- `queue_unavailable`: dispatch failed before worker execution. The reservation is released.

Check safe job IDs and error codes in logs. Do not add source URLs, signed object URLs, cookies, or raw extractor responses to application logs.

## Upgrades and retention

Compose pins RustFS 1.1.0 by image digest. Review release notes and repeat upload, signed-download, and deletion tests before changing that digest.

yt-dlp and gallery-dl track external platforms and need frequent reviewed updates. Keep their versions pinned in `apps/api/pyproject.toml`, run unit and live smoke tests, then roll out the known-good images. Do not auto-update engines inside running containers.

The sweeper runs every minute, recovers stale worker attempts, removes expired output, and deletes expired ALTCHA replay records. Scratch directories are attempt-scoped and removed in worker `finally` blocks. `/api/health/ready` checks PostgreSQL, Redis/RQ, scratch disk, and configured object storage; use it for orchestrator readiness rather than as a replacement for external monitoring. Add host-level alerts for old scratch directories, low disk, queue age, repeated extractor failure, and RustFS/PostgreSQL health before public launch.
