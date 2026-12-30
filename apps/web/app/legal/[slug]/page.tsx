import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Logo } from "@/components/Logo";

const documents: Record<string, { title: string; sections: Array<{ heading: string; body: string[] }> }> = {
  terms: {
    title: "Terms & fair use",
    sections: [
      { heading: "Media you may save", body: ["Use Latch only for public media you own, have permission to download, or are otherwise legally entitled to save. You are responsible for complying with copyright law and each source platform’s terms.", "Private, paid, DRM-protected, and live content are not supported. Public YouTube playlists are limited to 25 selected videos per job. Do not use Latch to redistribute another creator’s work without permission."] },
      { heading: "Credits", body: ["A verified account receives a one-time grant of 450 credits. Each inspection shows a fixed quote based on estimated duration, resolution, and transfer size.", "Credits are reserved when a job starts, captured only when the file is ready, and released if the job fails or is cancelled before completion. Credits have no cash value and are not sold in this release."] },
      { heading: "Service limits", body: ["Jobs are limited to three hours and 60 GB estimated source transfer in total, including all selected playlist items. Platform availability can change without notice. We do not promise that every public URL will remain accessible.", "Do not attempt to disrupt the service, create abusive volumes of accounts, probe non-public systems, or use the downloader as a proxy."] },
    ],
  },
  privacy: {
    title: "Privacy",
    sections: [
      { heading: "Account data", body: ["Latch stores your email address, a one-way password hash, download history, and credit transactions. Passwords and Instagram session credentials are never stored in the browser or job records."] },
      { heading: "Media and links", body: ["Submitted links and normalized media metadata are used to inspect and process your request. Downloaded files are temporary and are scheduled for deletion 60 minutes after completion. Inspection records expire after one hour.", "An optional operator-provided Instagram cookie may improve public Story access. Latch never asks for your Instagram password or accepts user platform cookies."] },
      { heading: "Operational data", body: ["Rate limits use IP addresses to protect the service. Logs use safe job identifiers and error codes rather than signed download URLs or platform credentials. Verification emails are sent through the configured SMTP provider.", "You may request account deletion or a privacy response through the contact address published by the deployment operator."] },
    ],
  },
  copyright: {
    title: "Copyright",
    sections: [
      { heading: "Respect creators", body: ["Downloading public media does not grant redistribution rights. Only save content when you own it, have the creator’s permission, or have another valid legal basis."] },
      { heading: "Report a concern", body: ["Copyright owners can contact the deployment operator with the source URL, a description of the work, proof of ownership or authority, and contact details. The operator should review valid reports promptly and block repeat abuse where required.", "Latch processes media temporarily and does not provide a public content library. Completed files expire automatically after 60 minutes."] },
    ],
  },
};

export function generateStaticParams() {
  return Object.keys(documents).map((slug) => ({ slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const document = documents[slug];
  if (!document) return {};
  return {
    title: document.title,
    description: document.sections[0]?.body[0],
    alternates: { canonical: `/legal/${slug}` },
  };
}
export default async function LegalPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const document = documents[slug];
  if (!document) notFound();
  return (
    <>
      <header className="site-header"><Link href="/"><Logo /></Link><Link className="button header-button" href="/">Back to downloader</Link></header>
      <main className="legal-page">
        <Link className="back-link" href="/">← Return home</Link>
        <p className="kicker">Latch policy</p>
        <h1>{document.title}</h1>
        <p className="legal-updated">Last updated December 29, 2026</p>
        {document.sections.map((section) => <section key={section.heading}><h2>{section.heading}</h2>{section.body.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}</section>)}
      </main>
    </>
  );
}
