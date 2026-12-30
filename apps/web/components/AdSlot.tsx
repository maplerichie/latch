"use client";

import Script from "next/script";
import { useEffect, useRef } from "react";
import type { AdPlacement, AdsConfig } from "@/lib/types";

declare global {
  interface Window {
    adsbygoogle?: Array<Record<string, never>>;
  }
}

export function AdSlot({ placement, config }: { placement: AdPlacement; config: AdsConfig }) {
  const initialized = useRef(false);
  const slot = config.slots[placement];
  const enabled = config.provider === "adsense" && config.client_id.startsWith("ca-pub-") && Boolean(slot);

  useEffect(() => {
    if (!enabled || initialized.current) return;
    try {
      (window.adsbygoogle = window.adsbygoogle || []).push({});
      initialized.current = true;
    } catch {
      // Ad blockers and network failures must not interrupt downloads.
    }
  }, [enabled]);

  if (!enabled) {
    return (
      <aside className={`ad-slot ad-placeholder ad-${placement}`} aria-label="Advertisement placeholder" data-ad-placement={placement}>
        Advertise here
      </aside>
    );
  }
  return (
    <aside className={`ad-slot ad-${placement}`} aria-label="Advertisement" data-ad-placement={placement}>
      <span className="ad-label">Advertisement</span>
      <ins
        className="adsbygoogle"
        data-ad-client={config.client_id}
        data-ad-slot={slot}
        data-ad-format="auto"
        data-full-width-responsive="true"
      />
      <Script
        id="latch-adsense"
        src={`https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=${encodeURIComponent(config.client_id)}`}
        strategy="lazyOnload"
        crossOrigin="anonymous"
      />
    </aside>
  );
}
