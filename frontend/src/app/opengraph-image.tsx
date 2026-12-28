import { ImageResponse } from "next/og";

export const alt = "VentureLens AI: diligence where every claim shows its evidence";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function Image() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "center",
        padding: 90, background: "#132230", color: "#f4f6f8" }}>
        <div style={{ fontSize: 40, opacity: 0.75 }}>VentureLens AI</div>
        <div style={{ fontSize: 76, marginTop: 24, lineHeight: 1.15 }}>Diligence where every claim shows its evidence.</div>
      </div>
    ),
    size,
  );
}
