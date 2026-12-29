"""Run one real end-to-end download and print resource/credit observations.

Example:
  PYTHONPATH=apps/api:apps/worker .venv/bin/python apps/api/scripts/smoke.py \
    --url https://www.youtube.com/watch?v=aqz-KE-bpKQ --mode audio
"""
import argparse
import json
import os
import resource
import time
import uuid

os.environ.setdefault("DATABASE_URL", "sqlite:///./data/smoke.db")
os.environ.setdefault("STORAGE_BACKEND", "local")
os.environ.setdefault("LOCAL_STORAGE_PATH", "./data/smoke-files")
os.environ.setdefault("WORKER_SCRATCH_PATH", "./data/smoke-scratch")
os.environ.setdefault("JOB_BACKEND", "background")
os.environ.setdefault("EXPOSE_DEV_TOKENS", "true")
os.environ["ENVIRONMENT"] = "development"

from fastapi.testclient import TestClient

from app.main import app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--mode", choices=["video", "audio", "images"], default="video")
    parser.add_argument("--quality", choices=["full_hd", "highest"], default="full_hd")
    args = parser.parse_args()
    started = time.monotonic()
    cpu_started = time.process_time()

    with TestClient(app) as client:
        response = client.post("/api/inspections", json={"url": args.url})
        response.raise_for_status()
        inspection = response.json()
        registered = client.post(
            "/api/auth/register",
            json={"email": f"smoke-{uuid.uuid4()}@example.com", "password": "correct-horse-42"},
        )
        registered.raise_for_status()
        token = registered.json()["dev_verification_token"]
        client.post("/api/auth/verify", json={"token": token}).raise_for_status()
        created = client.post(
            "/api/jobs",
            json={
                "inspection_id": inspection["id"],
                "mode": args.mode,
                "quality": args.quality,
                "asset_ids": [asset["id"] for asset in inspection["assets"] if asset["kind"] == "image"] if args.mode == "images" else [],
                "idempotency_key": str(uuid.uuid4()),
            },
        )
        created.raise_for_status()
        job_id = created.json()["id"]
        job = client.get(f"/api/jobs/{job_id}").json()
        downloaded = client.get(f"/api/jobs/{job_id}/download") if job["status"] == "ready" else None
        credits = client.get("/api/credits").json()
        print(json.dumps({
            "platform": inspection["platform"],
            "engine": inspection["engine"],
            "mode": args.mode,
            "quality": args.quality,
            "status": job["status"],
            "error_code": job["error_code"],
            "quote": job["quote"],
            "output_bytes": len(downloaded.content) if downloaded is not None else 0,
            "wall_seconds": round(time.monotonic() - started, 3),
            "process_cpu_seconds": round(time.process_time() - cpu_started, 3),
            "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
            "available_credits": credits["available"],
            "reserved_credits": credits["reserved"],
        }, indent=2))
        if job["status"] != "ready":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
