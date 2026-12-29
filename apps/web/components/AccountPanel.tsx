"use client";

import { useEffect, useRef } from "react";
import type { AdsConfig, Credits, Job, User } from "@/lib/types";
import { AdSlot } from "@/components/AdSlot";

export function AccountPanel({
  open,
  user,
  credits,
  jobs,
  ads,
  onClose,
  onLogout,
}: {
  open: boolean;
  user: User;
  credits: Credits | null;
  jobs: Job[];
  ads: AdsConfig;
  onClose: () => void;
  onLogout: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal();
    if (!open && dialog.current?.open) dialog.current.close();
  }, [open]);

  return (
    <dialog ref={dialog} className="account-dialog" onCancel={onClose}>
      <div className="account-inner">
        <div className="account-header">
          <div><p className="kicker">Your account</p><h2>Credits & downloads</h2><p>{user.email}</p></div>
          <button className="icon-button" onClick={onClose} aria-label="Close account panel">×</button>
        </div>
        <div className="credit-balance">
          <span>Available</span>
          <strong>{credits?.available ?? "—"}</strong>
          <small>credits</small>
          {Boolean(credits?.reserved) && <p>{credits?.reserved} reserved for active downloads</p>}
        </div>
        <h3>Recent downloads</h3>
        {jobs.length === 0 ? (
          <div className="empty-history"><p>No downloads yet.</p><span>Your completed and in-progress files will appear here.</span></div>
        ) : (
          <ul className="history-list">
            {jobs.map((job) => (
              <li key={job.id}>
                <div><strong>{job.title}</strong><span>{job.platform} · {job.mode} · {job.quote} credits</span></div>
                {job.status === "ready" ? <a href={`/api/jobs/${job.id}/download`}>Download</a> : <em>{job.status}</em>}
              </li>
            ))}
          </ul>
        )}
        <AdSlot placement="history" config={ads} />
        <button className="text-button logout-button" onClick={onLogout}>Sign out</button>
      </div>
    </dialog>
  );
}
