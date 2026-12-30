export type Platform = "youtube" | "tiktok" | "instagram" | "facebook" | "x" | "douyin" | "xiaohongshu";
export type Mode = "video" | "audio" | "images";
export type Quality = "full_hd" | "highest";
export type AdPlacement = "home" | "download" | "processing" | "history";

export interface AdsConfig {
  provider: "none" | "adsense";
  client_id: string;
  slots: Record<AdPlacement, string>;
}

export const disabledAds: AdsConfig = {
  provider: "none",
  client_id: "",
  slots: { home: "", download: "", processing: "", history: "" },
};

export interface FormatOption {
  quote: number;
  estimated_bytes: number;
  height?: number;
  container?: string;
  count?: number;
}

export interface MediaAsset {
  id: string;
  title?: string;
  kind: "image" | "video";
  position: number;
  size_bytes: number;
  extension?: string;
  duration_seconds?: number;
  options?: Inspection["options"];
}

export interface Inspection {
  id: string;
  canonical_url: string;
  platform: Platform;
  engine: string;
  media_type: "video" | "image" | "mixed" | "text" | "playlist";
  title: string;
  caption: string;
  thumbnail: string | null;
  duration_seconds: number | null;
  options: {
    video?: Record<Quality, FormatOption>;
    audio?: { highest: FormatOption };
    images?: { all: FormatOption };
  };
  assets: MediaAsset[];
}

export interface User {
  id: string;
  email: string;
  verified: boolean;
  is_superuser: boolean;
  is_suspended: boolean;
}

export interface Job {
  id: string;
  inspection_id: string;
  title: string;
  platform: Platform;
  mode: Mode;
  quality: Quality;
  quote: number;
  status: "queued" | "downloading" | "processing" | "uploading" | "ready" | "failed" | "cancelled" | "expired";
  progress: number;
  error_code: string | null;
  created_at: string;
  file: null | {
    filename: string;
    content_type: string;
    size_bytes: number;
    expires_at: string;
  };
}

export interface Credits {
  balance: number;
  reserved: number;
  available: number;
  entries: Array<{ kind: string; amount: number; job_id: string | null; created_at: string }>;
}
