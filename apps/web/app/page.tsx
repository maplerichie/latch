import { Home } from "@/components/Home";
import { siteOrigin } from "@/lib/site";

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebSite",
      "@id": `${siteOrigin}/#website`,
      url: siteOrigin,
      name: "Latch",
      description: "Self-hosted social media downloader for permitted public media.",
      inLanguage: "en",
    },
    {
      "@type": "WebApplication",
      "@id": `${siteOrigin}/#application`,
      url: siteOrigin,
      name: "Latch",
      applicationCategory: "MultimediaApplication",
      operatingSystem: "Any",
      isAccessibleForFree: true,
      description: "Download permitted public videos, audio, images, and bounded YouTube playlists with fixed quotes and temporary files.",
      featureList: [
        "YouTube videos, Shorts, audio, and playlists up to 25 selected videos",
        "TikTok, Instagram, Facebook, X, Douyin, and XiaoHongShu media inspection",
        "Fixed credit quotes and automatic release after failed jobs",
        "ZIP output for multi-item downloads",
        "Temporary downloads that expire after 60 minutes",
      ],
    },
    {
      "@type": "FAQPage",
      "@id": `${siteOrigin}/#faq`,
      mainEntity: [
        {
          "@type": "Question",
          name: "How do YouTube playlist downloads work?",
          acceptedAnswer: { "@type": "Answer", text: "Paste a public playlist link, choose up to 25 videos, and select video or audio. Latch quotes the selected items together and creates a ZIP when more than one item is downloaded." },
        },
        {
          "@type": "Question",
          name: "How are credits handled?",
          acceptedAnswer: { "@type": "Answer", text: "The fixed quote appears before a job starts. Credits are reserved at submission, captured only after the file is ready, and released if the job fails." },
        },
        {
          "@type": "Question",
          name: "Can I download any post?",
          acceptedAnswer: { "@type": "Answer", text: "Only download media you own or have permission to save. Private, live, DRM-protected, unavailable, and excessively large media are rejected." },
        },
      ],
    },
  ],
};

export default function Page() {
  return (
    <>
      <Home />
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData).replace(/</g, "\\u003c") }} />
    </>
  );
}
