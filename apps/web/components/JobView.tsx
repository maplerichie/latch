"use client";

import { formatBytes } from "@/lib/api";
import { AdSlot } from "@/components/AdSlot";
import type { AdsConfig, Job } from "@/lib/types";

const labels: Record<Job["status"], string> = {
  queued: "Download queued",
  downloading: "Downloading",
  processing: "Preparing your file",
  uploading: "Finishing up",
  ready: "Your file is ready",
  failed: "This download could not finish",
  cancelled: "Download cancelled",
  expired: "This file has expired",
};

export function JobView({ job, ads, onCancel, onReset }: { job: Job; ads: AdsConfig; onCancel: () => void; onReset: () => void }) {
  const active = ["queued", "downloading", "processing", "uploading"].includes(job.status);
  return (
    <section className={`job-section status-${job.status}`} aria-live="polite">
      <div className="job-topline">
        <span className="job-state-dot" />
        <span>{job.platform}</span>
        <span>{job.quote} credits</span>
      </div>
      <h2>{labels[job.status]}</h2>
      <p className="job-title">{job.title}</p>
      {active && (
        <>
          <progress max={1} value={Math.max(job.progress, 0.02)} aria-label="Download progress" />
          <div className="progress-caption"><span>{Math.round(job.progress * 100)}%</span>{job.status === "queued" && <span>You can close this page.</span>}</div>
        </>
      )}
      {job.status === "ready" && job.file && (
        <div className="ready-panel">
          <div className="file-icon" aria-hidden="true">↓</div>
          <div><strong>{job.file.filename}</strong><p>{formatBytes(job.file.size_bytes)} · available for 60 minutes</p></div>
          <a className="button primary" href={`/api/jobs/${job.id}/download`}>Download file</a>
        </div>
      )}
      {(job.status === "failed" || job.status === "cancelled") && (
        <div className="job-error">
          <p>{job.status === "cancelled" ? "No credits were used." : "The source could not provide this media. Your reserved credits were refunded."}</p>
          <button className="button secondary" onClick={onReset}>Try another link</button>
        </div>
      )}
      {job.status === "expired" && <button className="button secondary" onClick={onReset}>Inspect the link again</button>}
      {active && <AdSlot placement="processing" config={ads} />}
      <div className="job-actions">
        {["queued", "downloading"].includes(job.status) && <button className="text-button" onClick={onCancel}>Cancel and refund</button>}
        {job.status === "ready" && <button className="text-button" onClick={onReset}>Download another</button>}
      </div>
    </section>
  );
}
