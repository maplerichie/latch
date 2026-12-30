import { ImageResponse } from "next/og";

export const alt = "Latch social media downloader";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", padding: "72px", background: "#f5f7fa", color: "#17202a", fontFamily: "Arial, sans-serif" }}>
      <div style={{ display: "flex", alignItems: "center", fontSize: 46, fontWeight: 700 }}>
        <span style={{ color: "#3157d5", marginRight: 18 }}>[</span>
        <span>Latch</span>
        <span style={{ color: "#3157d5", marginLeft: 18 }}>]</span>
      </div>
      <div style={{ display: "flex", flexDirection: "column" }}>
        <div style={{ fontSize: 72, lineHeight: 1.08, letterSpacing: -3, maxWidth: 900 }}>Public media, ready to keep.</div>
        <div style={{ marginTop: 28, fontSize: 30, color: "#536174" }}>Video, audio, images, and YouTube playlists.</div>
      </div>
      <div style={{ display: "flex", fontSize: 23, color: "#536174" }}>YouTube · TikTok · Instagram · Facebook · X · Douyin · XiaoHongShu</div>
    </div>,
    size,
  );
}
