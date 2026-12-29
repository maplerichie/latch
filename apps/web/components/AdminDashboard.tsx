"use client";

import Link from "next/link";
import { FormEvent, KeyboardEvent as ReactKeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import { Logo } from "@/components/Logo";
import { OverviewPanel } from "@/components/admin/OverviewPanel";
import { Pagination, dateFormat, dateTimeFormat, label } from "@/components/admin/shared";
import { api, formatBytes } from "@/lib/api";
import type {
  Account,
  AccountAction,
  AccountDetail,
  AccountList,
  AdminJob,
  AuditList,
  JobList,
  Overview,
} from "@/lib/admin-types";
import type { User } from "@/lib/types";

type Tab = "overview" | "accounts" | "jobs" | "audit";
type PendingAction = { kind: "account"; account: Account; action: AccountAction } | { kind: "job"; job: AdminJob };
const tabs: Tab[] = ["overview", "accounts", "jobs", "audit"];
const actionLabels: Record<AccountAction, string> = {
  suspend: "Suspend account",
  reactivate: "Reactivate account",
  verify: "Verify account",
  promote: "Promote to superuser",
  demote: "Remove superuser access",
  revoke_sessions: "Revoke all sessions",
};
function formatAge(value: string) {
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  if (seconds < 60) return "Just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}
export function AdminDashboard() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);
  const [tab, setTab] = useState<Tab>("overview");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [days, setDays] = useState(7);
  const [accountData, setAccountData] = useState<AccountList | null>(null);
  const [jobData, setJobData] = useState<JobList | null>(null);
  const [auditData, setAuditData] = useState<AuditList | null>(null);
  const [accountSearch, setAccountSearch] = useState("");
  const [accountQuery, setAccountQuery] = useState("");
  const [accountState, setAccountState] = useState("all");
  const [verification, setVerification] = useState("all");
  const [role, setRole] = useState("all");
  const [sort, setSort] = useState("created_desc");
  const [accountOffset, setAccountOffset] = useState(0);
  const [jobSearch, setJobSearch] = useState("");
  const [jobQuery, setJobQuery] = useState("");
  const [jobStatus, setJobStatus] = useState("all");
  const [jobPlatform, setJobPlatform] = useState("all");
  const [jobOffset, setJobOffset] = useState(0);
  const [auditSearch, setAuditSearch] = useState("");
  const [auditQuery, setAuditQuery] = useState("");
  const [auditAction, setAuditAction] = useState("all");
  const [auditOffset, setAuditOffset] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<Account | null>(null);
  const [amount, setAmount] = useState("100");
  const [reason, setReason] = useState("");
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [selectedJob, setSelectedJob] = useState<AdminJob | null>(null);
  const [detail, setDetail] = useState<AccountDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState("");
  const creditDialog = useRef<HTMLDialogElement>(null);
  const actionDialog = useRef<HTMLDialogElement>(null);
  const jobDialog = useRef<HTMLDialogElement>(null);
  const detailDialog = useRef<HTMLDialogElement>(null);
  const overviewRequest = useRef(0);
  const accountRequest = useRef(0);
  const jobRequest = useRef(0);
  const auditRequest = useRef(0);

  const loadOverview = useCallback(async () => {
    const request = ++overviewRequest.current;
    try {
      const result = await api<Overview>(`/admin/overview?days=${days}`);
      if (request !== overviewRequest.current) return;
      setOverview(result);
      setError("");
    } catch (reason) {
      if (request === overviewRequest.current) setError(reason instanceof Error ? reason.message : "Could not load statistics.");
    }
  }, [days]);
  const loadAccounts = useCallback(async () => {
    const request = ++accountRequest.current;
    const params = new URLSearchParams({ query: accountQuery, state: accountState, verification, role, sort, limit: "25", offset: String(accountOffset) });
    try {
      const result = await api<AccountList>(`/admin/accounts?${params}`);
      if (request !== accountRequest.current) return;
      setAccountData(result);
      setError("");
    } catch (reason) {
      if (request === accountRequest.current) setError(reason instanceof Error ? reason.message : "Could not load accounts.");
    }
  }, [accountQuery, accountState, verification, role, sort, accountOffset]);
  const loadJobs = useCallback(async () => {
    const request = ++jobRequest.current;
    const params = new URLSearchParams({ query: jobQuery, status: jobStatus, platform: jobPlatform, limit: "25", offset: String(jobOffset) });
    try {
      const result = await api<JobList>(`/admin/jobs?${params}`);
      if (request !== jobRequest.current) return;
      setJobData(result);
      setError("");
    } catch (reason) {
      if (request === jobRequest.current) setError(reason instanceof Error ? reason.message : "Could not load jobs.");
    }
  }, [jobQuery, jobStatus, jobPlatform, jobOffset]);
  const loadAudit = useCallback(async () => {
    const request = ++auditRequest.current;
    const params = new URLSearchParams({ query: auditQuery, action: auditAction, limit: "50", offset: String(auditOffset) });
    try {
      const result = await api<AuditList>(`/admin/audit?${params}`);
      if (request !== auditRequest.current) return;
      setAuditData(result);
      setError("");
    } catch (reason) {
      if (request === auditRequest.current) setError(reason instanceof Error ? reason.message : "Could not load audit history.");
    }
  }, [auditQuery, auditAction, auditOffset]);

  useEffect(() => {
    api<{ user: User | null }>("/auth/me")
      .then((result) => setUser(result.user))
      .catch(() => setError("Could not check your administrator session."))
      .finally(() => setChecking(false));
  }, []);
  useEffect(() => { if (user?.is_superuser) void loadOverview(); }, [user, loadOverview]);
  useEffect(() => { if (user?.is_superuser) void loadAccounts(); }, [user, loadAccounts]);
  useEffect(() => { if (user?.is_superuser) void loadJobs(); }, [user, loadJobs]);
  useEffect(() => { if (user?.is_superuser) void loadAudit(); }, [user, loadAudit]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const data = new FormData(event.currentTarget);
    try {
      const result = await api<{ user: User }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: data.get("email"), password: data.get("password") }),
      });
      setUser(result.user);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not sign in."); }
    finally { setBusy(false); }
  }

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    setUser(null);
    setOverview(null);
    setAccountData(null);
    setJobData(null);
    setAuditData(null);
  }

  function showDialog(ref: React.RefObject<HTMLDialogElement | null>) {
    window.requestAnimationFrame(() => ref.current?.showModal());
  }

  function openAdjustment(account: Account) {
    detailDialog.current?.close();
    setDetail(null);
    setSelected(account);
    setAmount("100");
    setReason("");
    setError("");
    showDialog(creditDialog);
  }

  async function adjust(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      const result = await api<{ account: Account; entry: { amount: number } }>(`/admin/accounts/${selected.id}/credits`, {
        method: "POST",
        body: JSON.stringify({ amount: Number(amount), reason }),
      });
      setNotice(`${result.entry.amount > 0 ? "Added" : "Deducted"} ${Math.abs(result.entry.amount)} credits for ${result.account.email}.`);
      await Promise.all([loadAccounts(), loadOverview(), loadAudit()]);
      creditDialog.current?.close();
      setSelected(null);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not adjust credits."); }
    finally { setBusy(false); }
  }

  function openAccountAction(account: Account, action: AccountAction) {
    detailDialog.current?.close();
    setDetail(null);
    setPendingAction({ kind: "account", account, action });
    setReason("");
    setError("");
    showDialog(actionDialog);
  }

  function openJobDetails(job: AdminJob) {
    setSelectedJob(job);
    setError("");
    showDialog(jobDialog);
  }

  function openJobAction(job: AdminJob) {
    jobDialog.current?.close();
    setSelectedJob(null);
    setPendingAction({ kind: "job", job });
    setReason("");
    setError("");
    showDialog(actionDialog);
  }

  async function performAction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pendingAction) return;
    setBusy(true);
    setError("");
    try {
      const result = pendingAction.kind === "account"
        ? await api<{ message: string }>(`/admin/accounts/${pendingAction.account.id}/actions`, {
            method: "POST",
            body: JSON.stringify({ action: pendingAction.action, reason }),
          })
        : await api<{ message: string }>(`/admin/jobs/${pendingAction.job.id}/cancel`, {
            method: "POST",
            body: JSON.stringify({ reason }),
          });
      const revokedOwnSessions = pendingAction.kind === "account" && pendingAction.action === "revoke_sessions" && pendingAction.account.id === user?.id;
      if (revokedOwnSessions) {
        actionDialog.current?.close();
        setPendingAction(null);
        setUser(null);
        setOverview(null);
        setAccountData(null);
        setJobData(null);
        setAuditData(null);
        setError("Your sessions were revoked. Sign in again.");
        return;
      }
      setNotice(result.message);
      await Promise.all([loadAccounts(), loadOverview(), loadJobs(), loadAudit()]);
      actionDialog.current?.close();
      setPendingAction(null);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not complete the action."); }
    finally { setBusy(false); }
  }

  async function openDetail(account: Account) {
    setDetailLoading(account.id);
    setError("");
    try {
      setDetail(await api<AccountDetail>(`/admin/accounts/${account.id}`));
      showDialog(detailDialog);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load the account."); }
    finally { setDetailLoading(""); }
  }

function navigateTabs(event: ReactKeyboardEvent<HTMLDivElement>) {
    const current = tabs.indexOf(tab);
    let next = current;
    if (event.key === "ArrowRight") next = (current + 1) % tabs.length;
    else if (event.key === "ArrowLeft") next = (current - 1 + tabs.length) % tabs.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = tabs.length - 1;
    else return;
    event.preventDefault();
    setTab(tabs[next]);
    document.getElementById(`${tabs[next]}-tab`)?.focus();
  }

  const pendingTitle = pendingAction?.kind === "account" ? actionLabels[pendingAction.action] : "Cancel job";
  const pendingTarget = pendingAction?.kind === "account" ? pendingAction.account.email : pendingAction?.job.title;

  return (
    <div className="dash-page">
      <header className="dash-header">
        <Link href="/" className="logo-link" aria-label="Latch home"><Logo /></Link>
        <span className="dash-edition">Operations</span>
        <div className="dash-header-actions"><Link href="/">View site</Link>{user && <button type="button" onClick={logout}>Sign out</button>}</div>
      </header>

      <main className="dash-main">
        {checking ? <p className="dash-loading">Checking administrator access…</p> : !user ? (
          <section className="dash-login" aria-labelledby="dash-login-heading">
            <p className="dash-section-label">Restricted access</p><h1 id="dash-login-heading">Control room.</h1><p>Sign in with a superuser account to manage Latch.</p>
            <form onSubmit={login} aria-busy={busy}>
              <label htmlFor="dash-email">Email address</label><input id="dash-email" name="email" type="email" autoComplete="username" required />
              <label htmlFor="dash-password">Password</label><input id="dash-password" name="password" type="password" autoComplete="current-password" required />
              {error && <p className="form-error" role="alert">{error}</p>}
              <button className="button primary full" disabled={busy}>{busy ? "Signing in…" : "Sign in to operations"}</button>
            </form>
          </section>
        ) : !user.is_superuser ? (
          <section className="dash-login"><p className="dash-section-label">Restricted access</p><h1>Administrator access required.</h1><p>{user.email} is signed in, but it is not a superuser account.</p><button className="button primary" onClick={logout}>Sign in with another account</button></section>
        ) : (
          <>
            <div className="dash-title-row"><h1>Control room.</h1></div>
            <div className="dash-tabs" role="tablist" aria-label="Operations views" onKeyDown={navigateTabs}>
              {tabs.map((item) => (
                <button key={item} id={`${item}-tab`} type="button" role="tab" tabIndex={tab === item ? 0 : -1} aria-selected={tab === item} aria-controls={`${item}-panel`} onClick={() => { setTab(item); setNotice(""); setError(""); }}>
                  {item === "audit" ? "Audit log" : label(item)}
                </button>
              ))}
            </div>
            {error && <p className="dash-error" role="alert">{error}</p>}
            {notice && <p className="dash-notice" role="status">{notice}</p>}

            {tab === "overview" && overview && <OverviewPanel overview={overview} onPeriod={setDays} onFailures={() => { setJobStatus("failed"); setJobOffset(0); setTab("jobs"); }} />}

            {tab === "accounts" && (
              <section className="accounts-panel" id="accounts-panel" role="tabpanel" aria-labelledby="accounts-tab">
                <div className="accounts-heading"><div><h2>Account management</h2><p>{accountData?.total ?? 0} matching accounts</p></div></div>
                <form className="filter-bar" role="search" onSubmit={(event) => { event.preventDefault(); setAccountQuery(accountSearch.trim()); setAccountOffset(0); }}>
                  <fieldset disabled={busy}><label>Search email<input type="search" value={accountSearch} onChange={(event) => setAccountSearch(event.target.value)} placeholder="name@example.com" /></label>
                  <label>State<select value={accountState} onChange={(event) => { setAccountState(event.target.value); setAccountOffset(0); }}><option value="all">All states</option><option value="active">Active</option><option value="suspended">Suspended</option></select></label>
                  <label>Verification<select value={verification} onChange={(event) => { setVerification(event.target.value); setAccountOffset(0); }}><option value="all">All accounts</option><option value="verified">Verified</option><option value="pending">Pending</option></select></label>
                  <label>Role<select value={role} onChange={(event) => { setRole(event.target.value); setAccountOffset(0); }}><option value="all">All roles</option><option value="user">Users</option><option value="superuser">Superusers</option></select></label>
                  <label>Sort<select value={sort} onChange={(event) => { setSort(event.target.value); setAccountOffset(0); }}><option value="created_desc">Newest first</option><option value="email_asc">Email A–Z</option><option value="available_desc">Available credits</option></select></label>
                  <button className="button secondary" type="submit">Search</button></fieldset>
                </form>
                <div className="account-table-wrap" tabIndex={0} role="region" aria-label="Account table">
                  <table className="account-table">
                    <thead><tr><th>Account</th><th>Status</th><th>Available</th><th>Jobs</th><th>Sessions</th><th>Last activity</th><th aria-label="Actions" /></tr></thead>
                    <tbody>{accountData?.accounts.map((account) => (
                      <tr key={account.id}>
                        <td><strong>{account.email}</strong><span>Joined {dateFormat.format(new Date(account.created_at))}</span></td>
                        <td><span className={`account-status ${account.is_suspended ? "suspended" : account.verified ? "verified" : "pending"}`}>{account.is_suspended ? "Suspended" : account.verified ? "Verified" : "Pending"}</span>{account.is_superuser && <small>Superuser</small>}</td>
                        <td><strong>{account.available.toLocaleString()}</strong><span>{account.reserved} reserved</span></td>
                        <td>{account.job_count}<span>{account.credits_used} credits used</span></td>
                        <td>{account.session_count}</td>
                        <td>{account.last_job_at ? dateFormat.format(new Date(account.last_job_at)) : "No jobs"}</td>
                        <td className="row-actions"><button type="button" className="adjust-button" onClick={() => openDetail(account)} disabled={detailLoading === account.id}>{detailLoading === account.id ? "Loading…" : "Manage"}</button><button type="button" className="adjust-button" onClick={() => openAdjustment(account)} aria-label={`Adjust credits for ${account.email}`}>Adjust</button></td>
                      </tr>
                    ))}</tbody>
                  </table>
                  {accountData?.accounts.length === 0 && <p className="accounts-empty">No accounts match these filters.</p>}
                </div>
                {accountData && <Pagination name="Account" total={accountData.total} limit={accountData.limit} offset={accountData.offset} onPage={setAccountOffset} />}
              </section>
            )}

            {tab === "jobs" && (
              <section className="jobs-panel" id="jobs-panel" role="tabpanel" aria-labelledby="jobs-tab">
                <div className="accounts-heading"><div><h2>Job triage</h2><p>{jobData?.total ?? 0} matching jobs</p></div></div>
                <form className="filter-bar" role="search" onSubmit={(event) => { event.preventDefault(); setJobQuery(jobSearch.trim()); setJobOffset(0); }}>
                  <fieldset disabled={busy}><label>Search jobs<input type="search" value={jobSearch} onChange={(event) => setJobSearch(event.target.value)} placeholder="Job ID, source, title, or account" /></label>
                  <label>Status<select value={jobStatus} onChange={(event) => { setJobStatus(event.target.value); setJobOffset(0); }}><option value="all">All statuses</option>{["queued", "downloading", "processing", "uploading", "ready", "failed", "cancelled", "expired"].map((status) => <option key={status} value={status}>{label(status)}</option>)}</select></label>
                  <label>Platform<select value={jobPlatform} onChange={(event) => { setJobPlatform(event.target.value); setJobOffset(0); }}><option value="all">All platforms</option>{["youtube", "tiktok", "instagram", "facebook", "x", "douyin", "xiaohongshu"].map((platform) => <option key={platform} value={platform}>{label(platform)}</option>)}</select></label>
                  <button className="button secondary" type="submit">Search</button></fieldset>
                </form>
                <div className="account-table-wrap" tabIndex={0} role="region" aria-label="Job table">
                  <table className="account-table job-table">
                    <thead><tr><th>Job</th><th>Account</th><th>Status</th><th>Format</th><th>Reserved credits</th><th>Created</th><th aria-label="Actions" /></tr></thead>
                    <tbody>{jobData?.jobs.map((job) => (
                      <tr key={job.id}>
                        <td className="job-primary"><strong>{job.title}</strong><span className="job-meta"><code>#{job.id.slice(0, 8)}</code><span>{label(job.platform)}</span>{job.size_bytes > 0 && <span>{formatBytes(job.size_bytes)}</span>}</span></td>
                        <td><span className="account-email" title={job.user_email}>{job.user_email}</span></td>
                        <td><span className={`job-status ${job.status}`}>{label(job.status)}</span>{job.error_code && <small>{label(job.error_code)}</small>}</td>
                        <td>{label(job.mode)}<span>{label(job.quality)}</span></td>
                        <td className="credit-cell"><strong>{job.quote}</strong><span>credits</span></td>
                        <td><time dateTime={job.created_at} title={dateTimeFormat.format(new Date(job.created_at))}>{formatAge(job.created_at)}</time><span>{dateFormat.format(new Date(job.created_at))}</span></td>
                        <td><div className="row-actions"><button type="button" className="adjust-button" onClick={() => openJobDetails(job)}>Details</button>{["queued", "downloading"].includes(job.status) && <button type="button" className="adjust-button danger" onClick={() => openJobAction(job)}>Cancel & refund</button>}</div></td>
                      </tr>
                    ))}</tbody>
                  </table>
                  {jobData?.jobs.length === 0 && <p className="accounts-empty">No jobs match these filters.</p>}
                </div>
                {jobData && <Pagination name="Job" total={jobData.total} limit={jobData.limit} offset={jobData.offset} onPage={setJobOffset} />}
              </section>
            )}

            {tab === "audit" && (
              <section className="audit-panel" id="audit-panel" role="tabpanel" aria-labelledby="audit-tab">
                <div className="accounts-heading"><div><h2>Administrator audit log</h2><p>{auditData?.total ?? 0} recorded actions</p></div></div>
                <form className="filter-bar" role="search" onSubmit={(event) => { event.preventDefault(); setAuditQuery(auditSearch.trim()); setAuditOffset(0); }}>
                  <fieldset disabled={busy}><label>Search activity<input type="search" value={auditSearch} onChange={(event) => setAuditSearch(event.target.value)} placeholder="Account or reason" /></label>
                  <label>Action<select value={auditAction} onChange={(event) => { setAuditAction(event.target.value); setAuditOffset(0); }}><option value="all">All actions</option>{["credits_adjusted", "account_suspend", "account_reactivate", "account_verify", "account_promote", "account_demote", "account_revoke_sessions", "job_cancelled"].map((action) => <option key={action} value={action}>{label(action)}</option>)}</select></label>
                  <button className="button secondary" type="submit">Search</button></fieldset>
                </form>
                <div className="account-table-wrap" tabIndex={0} role="region" aria-label="Audit table">
                  <table className="account-table audit-table"><thead><tr><th>Time</th><th>Action</th><th>Administrator</th><th>Target</th><th>Reason & details</th></tr></thead>
                    <tbody>{auditData?.entries.map((entry) => <tr key={entry.id}><td>{dateTimeFormat.format(new Date(entry.created_at))}</td><td><strong>{label(entry.action)}</strong></td><td>{entry.actor_email || "Deleted administrator"}</td><td>{entry.target_email || entry.job_id || "—"}</td><td><strong>{entry.reason}</strong>{Object.keys(entry.details).length > 0 && <code>{JSON.stringify(entry.details)}</code>}</td></tr>)}</tbody>
                  </table>
                  {auditData?.entries.length === 0 && <p className="accounts-empty">No audit entries match these filters.</p>}
                </div>
                {auditData && <Pagination name="Audit" total={auditData.total} limit={auditData.limit} offset={auditData.offset} onPage={setAuditOffset} />}
              </section>
            )}
          </>
        )}
      </main>

      <dialog ref={creditDialog} className="adjust-dialog" aria-labelledby="credit-dialog-title" onCancel={() => setSelected(null)}>
        <form onSubmit={adjust} className="adjust-inner" aria-busy={busy}>
          <button type="button" className="icon-button dialog-close" aria-label="Close credit adjustment" onClick={() => { creditDialog.current?.close(); setSelected(null); }}>×</button>
          <p className="dash-section-label">Account credit</p><h2 id="credit-dialog-title">Adjust balance.</h2><p className="adjust-account">{selected?.email}</p><p className="adjust-available">{selected?.available.toLocaleString()} credits available</p>
          <label htmlFor="credit-amount">Credit adjustment</label><input id="credit-amount" type="number" min="-100000" max="100000" step="1" value={amount} onChange={(event) => setAmount(event.target.value)} required /><small>Use a negative number to deduct credits.</small>
          <label htmlFor="credit-reason">Reason</label><textarea id="credit-reason" value={reason} onChange={(event) => setReason(event.target.value)} minLength={3} maxLength={200} required placeholder="Why is this adjustment needed?" />
          {error && <p className="form-error" role="alert">{error}</p>}<button className="button primary full" disabled={busy}>{busy ? "Saving adjustment…" : "Save adjustment"}</button>
        </form>
      </dialog>

      <dialog ref={actionDialog} className="adjust-dialog" aria-labelledby="action-dialog-title" onCancel={() => setPendingAction(null)}>
        <form onSubmit={performAction} className="adjust-inner" aria-busy={busy}>
          <button type="button" className="icon-button dialog-close" aria-label="Close action dialog" onClick={() => { actionDialog.current?.close(); setPendingAction(null); }}>×</button>
          <p className="dash-section-label">Audited action</p><h2 id="action-dialog-title">{pendingTitle}.</h2><p className="adjust-account">{pendingTarget}</p>
          <p className="action-warning">{pendingAction?.kind === "job" ? `This requests cancellation and releases up to ${pendingAction.job.quote} reserved credits. A running extractor may take time to stop.` : "This change takes effect immediately and is recorded in the audit log."}</p>
          <label htmlFor="action-reason">Reason</label><textarea id="action-reason" value={reason} onChange={(event) => setReason(event.target.value)} minLength={3} maxLength={200} required placeholder="Why is this action needed?" />
          {error && <p className="form-error" role="alert">{error}</p>}<button className={`button full ${pendingAction?.kind === "job" || pendingAction?.action === "suspend" ? "danger-button" : "primary"}`} disabled={busy}>{busy ? "Applying action…" : pendingTitle}</button>
        </form>
      </dialog>

      <dialog ref={jobDialog} className="detail-dialog job-detail-dialog" aria-labelledby="job-dialog-title" onCancel={() => setSelectedJob(null)}>
        {selectedJob && <div className="detail-inner">
          <button type="button" className="icon-button dialog-close" aria-label="Close job details" onClick={() => { jobDialog.current?.close(); setSelectedJob(null); }}>×</button>
          <p className="dash-section-label">Job details</p><h2 id="job-dialog-title">{selectedJob.title}</h2>
          <div className="detail-badges"><span className={`job-status ${selectedJob.status}`}>{label(selectedJob.status)}</span><span className="account-status verified">{label(selectedJob.platform)}</span></div>
          <dl className="job-facts">
            <div><dt>Job ID</dt><dd><code>{selectedJob.id}</code></dd></div>
            <div><dt>Account</dt><dd>{selectedJob.user_email}</dd></div>
            <div className="job-source"><dt>Source URL</dt><dd><a href={selectedJob.canonical_url} target="_blank" rel="noreferrer">{selectedJob.canonical_url}</a></dd></div>
            <div><dt>Reserved credits</dt><dd>{selectedJob.quote} credits</dd></div>
            <div><dt>Format</dt><dd>{label(selectedJob.mode)} / {label(selectedJob.quality)}</dd></div>
            <div><dt>Progress</dt><dd>{Math.round(selectedJob.progress * 100)}%</dd></div>
            <div><dt>Created</dt><dd>{dateTimeFormat.format(new Date(selectedJob.created_at))}</dd></div>
            <div><dt>Last updated</dt><dd>{dateTimeFormat.format(new Date(selectedJob.updated_at))}</dd></div>
            <div><dt>Stored output</dt><dd>{selectedJob.size_bytes > 0 ? formatBytes(selectedJob.size_bytes) : "No stored file"}</dd></div>
            {selectedJob.error_code && <div className="job-error"><dt>Error code</dt><dd>{selectedJob.error_code}</dd></div>}
          </dl>
          {["queued", "downloading"].includes(selectedJob.status) && <button type="button" className="button danger-button" onClick={() => openJobAction(selectedJob)}>Cancel & refund</button>}
        </div>}
      </dialog>
      <dialog ref={detailDialog} className="detail-dialog" aria-labelledby="detail-dialog-title" onCancel={() => setDetail(null)}>
        {detail && <div className="detail-inner">
          <button type="button" className="icon-button dialog-close" aria-label="Close account details" onClick={() => { detailDialog.current?.close(); setDetail(null); }}>×</button>
          <p className="dash-section-label">Account details</p><h2 id="detail-dialog-title">{detail.account.email}</h2>
          <div className="detail-badges"><span className={`account-status ${detail.account.is_suspended ? "suspended" : detail.account.verified ? "verified" : "pending"}`}>{detail.account.is_suspended ? "Suspended" : detail.account.verified ? "Verified" : "Pending"}</span>{detail.account.is_superuser && <span className="account-status verified">Superuser</span>}</div>
          <dl className="detail-stats"><div><dt>Available</dt><dd>{detail.account.available}</dd></div><div><dt>Reserved</dt><dd>{detail.account.reserved}</dd></div><div><dt>Jobs</dt><dd>{detail.account.job_count}</dd></div><div><dt>Sessions</dt><dd>{detail.account.session_count}</dd></div></dl>
          <div className="account-actions" aria-label="Account actions">
            <button type="button" className="button secondary" onClick={() => openAdjustment(detail.account)}>Adjust credits</button>
            {!detail.account.verified && <button type="button" className="button secondary" onClick={() => openAccountAction(detail.account, "verify")}>Verify account</button>}
            {!detail.account.is_superuser ? <button type="button" className="button secondary" onClick={() => openAccountAction(detail.account, "promote")}>Promote</button> : detail.account.id !== user?.id && <button type="button" className="button secondary" onClick={() => openAccountAction(detail.account, "demote")}>Remove admin</button>}
            <button type="button" className="button secondary" onClick={() => openAccountAction(detail.account, "revoke_sessions")}>Revoke sessions</button>
            {detail.account.id !== user?.id && (detail.account.is_suspended ? <button type="button" className="button secondary" onClick={() => openAccountAction(detail.account, "reactivate")}>Reactivate</button> : <button type="button" className="button danger-button" onClick={() => openAccountAction(detail.account, "suspend")}>Suspend</button>)}
          </div>
          <section className="detail-section"><h3>Recent jobs</h3>{detail.jobs.length === 0 ? <p className="dash-empty">No jobs for this account.</p> : <ul className="detail-list">{detail.jobs.map((job) => <li key={job.id}><div><strong>{job.title}</strong><span>{label(job.platform)} · {label(job.mode)}</span></div><span className={`job-status ${job.status}`}>{label(job.status)}</span><em>{job.quote} cr</em></li>)}</ul>}</section>
          <section className="detail-section"><h3>Credit ledger</h3><ul className="detail-list">{detail.entries.map((entry, index) => <li key={`${entry.created_at}-${index}`}><div><strong>{label(entry.kind)}</strong><span>{entry.note || dateTimeFormat.format(new Date(entry.created_at))}</span></div><em>{entry.amount > 0 && entry.kind !== "capture" ? "+" : entry.kind === "capture" || entry.kind === "reserve" ? "-" : "+"}{entry.amount}</em></li>)}</ul></section>
          <section className="detail-section"><h3>Admin history</h3>{detail.activity.length === 0 ? <p className="dash-empty">No admin actions for this account.</p> : <ul className="detail-list">{detail.activity.map((entry) => <li key={entry.id}><div><strong>{label(entry.action)}</strong><span>{entry.reason}</span></div><time>{dateTimeFormat.format(new Date(entry.created_at))}</time></li>)}</ul>}</section>
        </div>}
      </dialog>
    </div>
  );
}
