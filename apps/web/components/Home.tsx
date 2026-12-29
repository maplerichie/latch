"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { AccountPanel } from "@/components/AccountPanel";
import { AuthDialog } from "@/components/AuthDialog";
import { JobView } from "@/components/JobView";
import { Logo } from "@/components/Logo";
import { MediaResult } from "@/components/MediaResult";
import { api } from "@/lib/api";
import type { AdsConfig, Credits, Inspection, Job, Mode, Quality, User } from "@/lib/types";
import { disabledAds } from "@/lib/types";
import { AdSlot } from "@/components/AdSlot";

type Submission = { mode: Mode; quality: Quality; assetIds: string[] };

export function Home() {
  const [url, setUrl] = useState("");
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [credits, setCredits] = useState<Credits | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [authOpen, setAuthOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [siteKey, setSiteKey] = useState("");
  const [captchaProvider, setCaptchaProvider] = useState<"disabled" | "altcha" | "turnstile">("disabled");
  const [ads, setAds] = useState<AdsConfig>(disabledAds);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<Submission | null>(null);

  const loadAccount = useCallback(async () => {
    try {
      const [creditData, jobData] = await Promise.all([api<Credits>("/credits"), api<Job[]>("/jobs")]);
      setCredits(creditData);
      setJobs(jobData);
    } catch {
      setCredits(null);
    }
  }, []);

  useEffect(() => {
    api<{ user: User | null }>("/auth/me").then((result) => {
      setUser(result.user);
      if (result.user) loadAccount();
    }).catch(() => undefined);
    api<{ turnstile_site_key: string; captcha_provider: "disabled" | "altcha" | "turnstile"; ads: AdsConfig }>("/config").then((result) => {
      setSiteKey(result.turnstile_site_key);
      setCaptchaProvider(result.captcha_provider);
      setAds(result.ads);
    }).catch(() => undefined);
    const draft = sessionStorage.getItem("latch-draft");
    if (draft) {
      try {
        setInspection(JSON.parse(draft));
        setUrl(sessionStorage.getItem("latch-draft-url") || "");
      } catch {
        sessionStorage.removeItem("latch-draft");
        sessionStorage.removeItem("latch-draft-url");
      }
    }
  }, [loadAccount]);

  useEffect(() => {
    if (!job || !["queued", "downloading", "processing", "uploading"].includes(job.status)) return;
    let stopped = false;
    const timer = window.setTimeout(async () => {
      try {
        const updated = await api<Job>(`/jobs/${job.id}`);
        if (!stopped) {
          setJob(updated);
          if (["ready", "failed", "cancelled"].includes(updated.status)) loadAccount();
        }
      } catch (reason) {
        if (!stopped) setError(reason instanceof Error ? reason.message : "Could not refresh progress.");
      }
    }, 1200);
    return () => { stopped = true; window.clearTimeout(timer); };
  }, [job, loadAccount]);

  async function inspect(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api<Inspection>("/inspections", { method: "POST", body: JSON.stringify({ url }) });
      setInspection(result);
      setJob(null);
      sessionStorage.setItem("latch-draft", JSON.stringify(result));
      sessionStorage.setItem("latch-draft-url", url);
      window.setTimeout(() => {
        const heading = document.getElementById("result-heading");
        heading?.scrollIntoView({ behavior: "smooth", block: "start" });
        heading?.focus({ preventScroll: true });
      }, 50);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not inspect that link.");
    } finally {
      setBusy(false);
    }
  }

  async function paste() {
    try {
      const value = await navigator.clipboard.readText();
      if (value) setUrl(value.trim());
      else setError("Your clipboard is empty.");
    } catch {
      setError("Clipboard access is unavailable. Paste the link into the field instead.");
    }
  }

  async function submit(mode: Mode, quality: Quality, assetIds: string[], authenticated = false) {
    if (!inspection) return;
    if (!user && !authenticated) {
      pending.current = { mode, quality, assetIds };
      setAuthOpen(true);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api<Job>("/jobs", {
        method: "POST",
        body: JSON.stringify({
          inspection_id: inspection.id,
          mode,
          quality,
          asset_ids: assetIds,
          idempotency_key: crypto.randomUUID(),
        }),
      });
      setJob(result);
      pending.current = null;
      loadAccount();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start the download.");
    } finally {
      setBusy(false);
    }
  }

  async function authenticated(newUser: User) {
    setUser(newUser);
    setAuthOpen(false);
    await loadAccount();
    if (pending.current) {
      const selection = pending.current;
      await submit(selection.mode, selection.quality, selection.assetIds, true);
    }
  }

  async function cancel() {
    if (!job) return;
    try {
      const updated = await api<Job>(`/jobs/${job.id}/cancel`, { method: "POST" });
      setJob(updated);
      loadAccount();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not cancel this download.");
    }
  }

  function reset() {
    setJob(null);
    setInspection(null);
    setUrl("");
    setError("");
    sessionStorage.removeItem("latch-draft");
    sessionStorage.removeItem("latch-draft-url");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    setUser(null);
    setCredits(null);
    setJobs([]);
    setAccountOpen(false);
  }

  return (
    <>
      <header className="site-header">
        <Link href="/" className="logo-link"><Logo /></Link>
        {user ? (
          <button className="account-button" onClick={() => setAccountOpen(true)} aria-label="Open account panel">
            <span>{credits?.available ?? "—"} credits</span><i aria-hidden="true">{user.email.charAt(0).toUpperCase()}</i>
          </button>
        ) : <button className="button header-button" onClick={() => setAuthOpen(true)}>Free account</button>}
      </header>

      <main className={inspection || job ? "has-media" : undefined}>
        <section className="hero">
          {inspection || job ? <h1 className="sr-only">Download media</h1> : <div className="hero-copy"><h1>Paste a link.</h1></div>}
          <div className="paste-wrap">
            <form className={`paste-form${inspection || job ? " has-reset" : ""}`} onSubmit={inspect} aria-busy={busy}>
              <label className="sr-only" htmlFor="media-url">Media link</label>
              <div className="url-row">
                <input
                  id="media-url"
                  type="url"
                  value={url}
                  onChange={(event) => setUrl(event.target.value)}
                  placeholder="https://www.youtube.com/watch?v=…"
                  required
                  autoComplete="off"
                  disabled={busy}
                />
                <button type="button" className="paste-button" onClick={paste} disabled={busy}>
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5h8m-9 4H5v12h12v-2M9 3h10v12H9z" /></svg>
                  Paste
                </button>
              </div>
              {error && <p className="form-error hero-error" role="alert">{error}</p>}
              <button className="button primary inspect-button" disabled={busy || !url.trim()} type="submit">
                <span>{busy ? "Checking…" : "Get media"}</span>
              </button>
              {(inspection || job) && <button type="button" className="new-link-button" onClick={reset} disabled={busy}>New link</button>}
            </form>
          </div>
        </section>

        {!inspection && !job && <div className="platform-strip" role="group" aria-label="Supported platforms">
          {['YouTube', 'TikTok', 'Instagram', 'Facebook', 'X / Twitter', 'Douyin', 'XiaoHongShu'].map((name) => <strong key={name}>{name}</strong>)}
        </div>}
        {!inspection && !job && <AdSlot placement="home" config={ads} />}

        {job ? <JobView job={job} ads={ads} onCancel={cancel} onReset={reset} /> : inspection && (
          <MediaResult
            key={inspection.id}
            ads={ads}
            inspection={inspection}
            availableCredits={user ? credits?.available ?? null : null}
            busy={busy}
            onDownload={submit}
          />
        )}
      </main>

      <footer>
        <p>Only save media you have permission to download.</p>
        <nav aria-label="Legal"><Link href="/legal/terms">Terms</Link><Link href="/legal/privacy">Privacy</Link><Link href="/legal/copyright">Copyright</Link></nav>
      </footer>

      <AuthDialog open={authOpen} onClose={() => setAuthOpen(false)} onSuccess={authenticated} siteKey={siteKey} captchaProvider={captchaProvider} />
      {user && <AccountPanel open={accountOpen} user={user} credits={credits} jobs={jobs} ads={ads} onClose={() => setAccountOpen(false)} onLogout={logout} />}
    </>
  );
}
