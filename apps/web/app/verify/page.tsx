"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";

function VerifyContent() {
  const params = useSearchParams();
  const router = useRouter();
  const [error, setError] = useState("");

  useEffect(() => {
    const token = params.get("token");
    if (!token) {
      setError("This verification link is missing its token.");
      return;
    }
    api("/auth/verify", { method: "POST", body: JSON.stringify({ token }) })
      .then(() => {
        sessionStorage.setItem("latch-verified", "1");
        router.replace("/");
      })
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Verification failed."));
  }, [params, router]);

  return (
    <main className="verify-page">
      <div>
        <p className="kicker">Account verification</p>
        <h1>{error ? "This link did not work." : "Verifying your account…"}</h1>
        <p>{error || "Your 450 credits will be ready in a moment. Your media selection is preserved in this tab."}</p>
        {error && <Link className="button primary" href="/">Return to Latch</Link>}
      </div>
    </main>
  );
}

export default function VerifyPage() {
  return <Suspense fallback={<main className="verify-page"><p>Loading verification…</p></main>}><VerifyContent /></Suspense>;
}
