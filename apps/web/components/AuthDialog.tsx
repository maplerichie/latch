"use client";

import { createElement, FormEvent, useEffect, useRef, useState } from "react";
import "altcha";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

declare global {
  interface Window {
    turnstile?: { render: (element: HTMLElement, options: Record<string, unknown>) => void };
  }
}

type AuthResult = { user: User; verification_required: boolean; dev_verification_token: string | null };

export function AuthDialog({
  open,
  onClose,
  onSuccess,
  siteKey,
  captchaProvider,
}: {
  open: boolean;
  onClose: () => void;
  onSuccess: (user: User) => void;
  siteKey?: string;
  captchaProvider: "disabled" | "altcha" | "turnstile";
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const captcha = useRef<HTMLDivElement>(null);
  const captchaToken = useRef("");
  const [mode, setMode] = useState<"register" | "login">("register");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal();
    if (!open && dialog.current?.open) dialog.current.close();
  }, [open]);

  useEffect(() => {
    if (!open || captchaProvider !== "turnstile" || !siteKey || mode !== "register" || !captcha.current) return;
    const render = () => {
      if (captcha.current && window.turnstile) {
        captcha.current.innerHTML = "";
        window.turnstile.render(captcha.current, {
          sitekey: siteKey,
          callback: (token: string) => { captchaToken.current = token; },
        });
      }
    };
    if (window.turnstile) render();
    else {
      const script = document.createElement("script");
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js";
      script.async = true;
      script.onload = render;
      document.head.appendChild(script);
    }
  }, [open, siteKey, mode, captchaProvider]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    const data = new FormData(event.currentTarget);
    try {
      if (mode === "login") {
        const result = await api<AuthResult>("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email: data.get("email"), password: data.get("password") }),
        });
        onSuccess(result.user);
      } else {
        const result = await api<AuthResult>("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email: data.get("email"),
            password: data.get("password"),
            captcha_token: captchaProvider === "altcha" ? data.get("altcha") : captchaToken.current || null,
          }),
        });
        if (result.dev_verification_token) {
          const verified = await api<AuthResult>("/auth/verify", {
            method: "POST",
            body: JSON.stringify({ token: result.dev_verification_token }),
          });
          onSuccess(verified.user);
        } else {
          setMessage("Check your email to verify your account and receive 450 credits. Your media selection will stay here.");
        }
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not continue. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setBusy(true);
    setError("");
    try {
      const result = await api<{ status: string }>("/auth/resend-verification", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(result.status);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not resend the verification email.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} className="auth-dialog" onCancel={onClose} onClick={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <div className="dialog-inner">
        <button className="icon-button dialog-close" onClick={onClose} aria-label="Close account dialog">×</button>
        <h2>{mode === "register" ? "Create your account." : "Sign in."}</h2>
        {mode === "register" && <p className="dialog-copy">450 credits included.</p>}
        <div className="auth-tabs" role="tablist" aria-label="Account action">
          <button role="tab" aria-selected={mode === "register"} onClick={() => { setMode("register"); setError(""); }}>Create account</button>
          <button role="tab" aria-selected={mode === "login"} onClick={() => { setMode("login"); setError(""); }}>Sign in</button>
        </div>
        <form onSubmit={submit} className="auth-form">
          <label htmlFor="auth-email">Email address</label>
          <input id="auth-email" name="email" type="email" autoComplete="email" required placeholder="you@example.com" value={email} onChange={(event) => setEmail(event.target.value)} />
          <label htmlFor="auth-password">Password</label>
          <input id="auth-password" name="password" type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} minLength={10} required placeholder="At least 10 characters" />
          {mode === "register" && captchaProvider === "altcha" && createElement("altcha-widget", {
            challenge: "/api/auth/altcha-challenge",
            auto: "onload",
            className: "captcha altcha-widget",
          })}
          {mode === "register" && captchaProvider === "turnstile" && siteKey && <div ref={captcha} className="captcha" />}
          {error && <p className="form-error" role="alert">{error}</p>}
          {message && <p className="form-success" role="status">{message}</p>}
          {message && mode === "register" && <button type="button" className="text-button resend-button" onClick={resend} disabled={busy}>Resend verification email</button>}
          <button className="button primary full" disabled={busy} type="submit">
            {busy ? "Please wait…" : mode === "register" ? "Create free account" : "Sign in"}
          </button>
        </form>
        <p className="fine-print">By continuing, you agree to save only media you own or have permission to download.</p>
      </div>
    </dialog>
  );
}
