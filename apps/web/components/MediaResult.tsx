"use client";

import { useMemo, useState } from "react";
import { CaptionPanel } from "@/components/CaptionPanel";
import { AdSlot } from "@/components/AdSlot";
import { formatBytes, formatDuration } from "@/lib/api";
import type { AdsConfig, Inspection, Mode, Quality } from "@/lib/types";

const platformNames: Record<Inspection["platform"], string> = {
  youtube: "YouTube",
  tiktok: "TikTok",
  instagram: "Instagram",
  facebook: "Facebook",
  x: "X / Twitter",
  douyin: "Douyin",
  xiaohongshu: "XiaoHongShu",
};

export function MediaResult({
  inspection,
  ads,
  availableCredits,
  busy,
  onDownload,
}: {
  inspection: Inspection;
  ads: AdsConfig;
  availableCredits: number | null;
  busy: boolean;
  onDownload: (mode: Mode, quality: Quality, assetIds: string[]) => void;
}) {
  const isText = inspection.media_type === "text";
  const isPlaylist = inspection.media_type === "playlist";
  const images = useMemo(() => inspection.assets.filter((asset) => asset.kind === "image"), [inspection]);
  const videos = useMemo(() => inspection.assets.filter((asset) => asset.kind === "video"), [inspection]);
  const [mode, setMode] = useState<Mode>(inspection.options.video ? "video" : "images");
  const [quality, setQuality] = useState<Quality>("full_hd");
  const [selectedImages, setSelectedImages] = useState<string[]>(images.map((asset) => asset.id));
  const [selectedVideo, setSelectedVideo] = useState(videos[0]?.id || "");
  const [selectedPlaylist, setSelectedPlaylist] = useState<string[]>(videos.map((asset) => asset.id));

  const activeOptions = selectedVideo && mode !== "images"
    ? videos.find((asset) => asset.id === selectedVideo)?.options || inspection.options
    : inspection.options;
  const chosenImages = images.filter((asset) => selectedImages.includes(asset.id));
  const chosenVideos = isPlaylist
    ? videos.filter((asset) => selectedPlaylist.includes(asset.id))
    : videos.filter((asset) => asset.id === selectedVideo);
  const imageBytes = chosenImages.reduce((sum, asset) => sum + asset.size_bytes, 0);
  const imageQuote = Math.ceil(2 + chosenImages.length * 0.5 + imageBytes / 1_000_000_000);
  const mediaOption = mode === "video" ? activeOptions.video?.[quality] : activeOptions.audio?.highest;
  const mediaBytes = chosenVideos.length > 0 ? chosenVideos.reduce((sum, asset) => {
    const item = mode === "video" ? asset.options?.video?.[quality] : asset.options?.audio?.highest;
    return sum + (item?.estimated_bytes || 0);
  }, 0) : mediaOption?.estimated_bytes || 0;
  const mediaQuote = chosenVideos.length > 0 ? chosenVideos.reduce((sum, asset) => {
    const item = mode === "video" ? asset.options?.video?.[quality] : asset.options?.audio?.highest;
    return sum + (item?.quote || 0);
  }, 0) : mediaOption?.quote || 0;
  const option = mode === "images"
    ? { quote: imageQuote, estimated_bytes: imageBytes, container: chosenImages.length === 1 ? chosenImages[0]?.extension || "jpg" : "zip" }
    : mediaOption
      ? { ...mediaOption, quote: mediaQuote, estimated_bytes: mediaBytes, container: chosenVideos.length > 1 ? "zip" : mediaOption.container }
      : undefined;
  const assetIds = mode === "images" ? selectedImages : isPlaylist ? selectedPlaylist : selectedVideo ? [selectedVideo] : [];
  const insufficient = availableCredits !== null && option !== undefined && availableCredits < option.quote;
  const selectedDuration = chosenVideos.reduce((sum, asset) => sum + (asset.duration_seconds || 0), 0);

  function toggleImage(id: string) {
    setSelectedImages((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id]);
  }

  return (
    <section className="result-section" aria-labelledby="result-heading">
      <div className="download-workspace">
        <div className="media-pane">
          <div className={`media-preview ${!inspection.thumbnail ? "preview-fallback" : ""}`}>
            {isText ? (
              <span className="text-preview" aria-hidden="true">Aa</span>
            ) : inspection.thumbnail ? (
              // External platform thumbnails cannot use a fixed Next.js image allowlist.
              // eslint-disable-next-line @next/next/no-img-element
              <img src={inspection.thumbnail} alt="" referrerPolicy="no-referrer" />
            ) : (
              <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M12 8h40v48H12zM22 22l20 10-20 10z" /></svg>
            )}
          </div>
          <div className="media-copy">
            <span className="platform-badge">{platformNames[inspection.platform]}</span>
            <h2 id="result-heading" tabIndex={-1}>{inspection.title}</h2>
            <p>{isText ? "Text-only post" : <>{formatDuration(isPlaylist ? selectedDuration : inspection.duration_seconds)} <span>·</span> {isPlaylist ? `${videos.length} playlist videos` : "Original source"}</>}</p>
          </div>
          <CaptionPanel caption={inspection.caption} defaultOpen={isText} />
          {isText && <p className="text-only-note">No downloadable media found. This text is free to copy.</p>}
        </div>

        {!isText && <div className="download-options">
          <div className="mode-tabs" role="tablist" aria-label="Download format">
            {inspection.options.video && <button role="tab" aria-selected={mode === "video"} onClick={() => setMode("video")}>Video</button>}
            {inspection.options.audio && <button role="tab" aria-selected={mode === "audio"} onClick={() => setMode("audio")}>Audio</button>}
            {inspection.options.images && <button role="tab" aria-selected={mode === "images"} onClick={() => setMode("images")}>Images <span>{images.length}</span></button>}
          </div>

          {videos.length > 0 && mode !== "images" && !isPlaylist && (
            <label className="select-label" htmlFor="video-item">Video item
              <select id="video-item" value={selectedVideo} onChange={(event) => setSelectedVideo(event.target.value)}>
                {videos.map((asset) => <option key={asset.id} value={asset.id}>Item {asset.position} · {formatDuration(asset.duration_seconds)}</option>)}
              </select>
            </label>
          )}

          {isPlaylist && videos.length > 0 && mode !== "images" && (
            <div className="playlist-picker">
              <div className="image-picker-heading">
                <span>Select playlist videos · {selectedPlaylist.length} of {videos.length}</span>
                <div className="playlist-picker-actions">
                  <button type="button" onClick={() => setSelectedPlaylist(videos.map((asset) => asset.id))}>Select all</button>
                  <button type="button" onClick={() => setSelectedPlaylist([])}>Clear</button>
                </div>
              </div>
              <ol className="playlist-items">
                {videos.map((asset) => {
                  const item = mode === "video" ? asset.options?.video?.[quality] : asset.options?.audio?.highest;
                  return (
                    <li key={asset.id}>
                      <label>
                        <input
                          type="checkbox"
                          checked={selectedPlaylist.includes(asset.id)}
                          onChange={() => setSelectedPlaylist((current) => current.includes(asset.id)
                            ? current.filter((id) => id !== asset.id)
                            : [...current, asset.id])}
                        />
                        <span className="playlist-item-copy">
                          <strong>{asset.position}. {asset.title || `Video ${asset.position}`}</strong>
                          <small>{formatDuration(asset.duration_seconds)} · {item?.quote || 0} credits</small>
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ol>
              {selectedPlaylist.length === 0 && <p className="form-error">Select at least one playlist video.</p>}
            </div>
          )}
          {mode === "video" && (
            <fieldset className="quality-options">
              <legend>Quality</legend>
              <label className={quality === "full_hd" ? "selected" : ""}>
                <input type="radio" name="quality" value="full_hd" checked={quality === "full_hd"} onChange={() => setQuality("full_hd")} />
                <span><strong>Full HD</strong><small>Up to 1080p</small></span>
                <em>{activeOptions.video?.full_hd.quote} credits</em>
              </label>
              <label className={quality === "highest" ? "selected" : ""}>
                <input type="radio" name="quality" value="highest" checked={quality === "highest"} onChange={() => setQuality("highest")} />
                <span><strong>Highest quality</strong><small>Best available</small></span>
                <em>{activeOptions.video?.highest.quote} credits</em>
              </label>
            </fieldset>
          )}

          {mode === "audio" && (
            <div className="audio-choice">
              <strong>Highest quality audio</strong>
              <span>{inspection.options.audio?.highest.container?.toUpperCase()}</span>
            </div>
          )}

          {mode === "images" && (
            <div className="image-picker">
              <div className="image-picker-heading">
                <span>Select images</span>
                <button onClick={() => setSelectedImages(selectedImages.length === images.length ? [] : images.map((asset) => asset.id))}>
                  {selectedImages.length === images.length ? "Clear all" : "Select all"}
                </button>
              </div>
              <div className="asset-grid">
                {images.map((asset) => (
                  <label key={asset.id} className={selectedImages.includes(asset.id) ? "asset selected" : "asset"}>
                    <input type="checkbox" checked={selectedImages.includes(asset.id)} onChange={() => toggleImage(asset.id)} />
                    <span>{String(asset.position).padStart(2, "0")}</span>
                    <small>{formatBytes(asset.size_bytes)}</small>
                  </label>
                ))}
              </div>
              {selectedImages.length === 0 && <p className="form-error">Select at least one image.</p>}
            </div>
          )}

          {option && (
            <div className="download-summary">
              <div><span>Size</span><strong>{formatBytes(option.estimated_bytes)}</strong></div>
              <div><span>Format</span><strong>{option.container?.toUpperCase() || "Original"}</strong></div>
              <div className="quote"><span>Cost</span><strong>{option.quote} credits</strong></div>
            </div>
          )}
          {insufficient && <p className="insufficient" role="alert">You have {availableCredits} credits available. This job needs {option?.quote}.</p>}
          <button
            className="button primary download-button"
            disabled={busy || !option || (mode === "images" && selectedImages.length === 0) || (isPlaylist && mode !== "images" && selectedPlaylist.length === 0) || insufficient}
            onClick={() => option && onDownload(mode, mode === "audio" ? "highest" : quality, assetIds)}
          >
            {busy ? "Starting download…" : availableCredits === null ? `Sign up & download · ${option?.quote || 0} credits` : `Download now · ${option?.quote || 0} credits`}
          </button>
          <p className="rights-note">Permission required. Failed jobs refund automatically.</p>
        </div>}
      </div>
      <AdSlot placement="download" config={ads} />
    </section>
  );
}
