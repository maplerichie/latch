import type { Metadata } from "next";
import { Archivo } from "next/font/google";
import { siteUrl } from "@/lib/site";
import "./globals.css";

const archivo = Archivo({ subsets: ["latin"], variable: "--font-archivo" });
const description = "Download permitted public videos, audio, images, and YouTube playlists from supported social platforms with clear fixed quotes.";

export const metadata: Metadata = {
  metadataBase: siteUrl,
  title: {
    default: "Latch — Social media downloader",
    template: "%s · Latch",
  },
  description,
  applicationName: "Latch",
  keywords: ["social media downloader", "YouTube playlist downloader", "video downloader", "audio downloader", "self-hosted downloader"],
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    url: "/",
    siteName: "Latch",
    title: "Latch — Social media downloader",
    description,
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "Latch social media downloader" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "Latch — Social media downloader",
    description,
    images: ["/opengraph-image"],
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" data-scroll-behavior="smooth"><body className={archivo.variable}>{children}</body></html>;
}
