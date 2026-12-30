import type { MetadataRoute } from "next";
import { siteOrigin } from "@/lib/site";

export default function sitemap(): MetadataRoute.Sitemap {
  const lastModified = new Date();
  return [
    { url: siteOrigin, lastModified, changeFrequency: "weekly", priority: 1 },
    { url: `${siteOrigin}/legal/terms`, lastModified, changeFrequency: "yearly", priority: 0.4 },
    { url: `${siteOrigin}/legal/privacy`, lastModified, changeFrequency: "yearly", priority: 0.4 },
    { url: `${siteOrigin}/legal/copyright`, lastModified, changeFrequency: "yearly", priority: 0.4 },
  ];
}
