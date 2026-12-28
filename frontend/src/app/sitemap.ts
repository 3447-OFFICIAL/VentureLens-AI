import type { MetadataRoute } from "next";

export const dynamic = "force-dynamic"; // the public address is known when running, not when building

export default function sitemap(): MetadataRoute.Sitemap {
  const site = process.env.APP_URL || "http://localhost:3000";
  return ["/", "/how-it-works", "/security", "/privacy", "/terms"].map((path) => ({ url: new URL(path, site).href }));
}
