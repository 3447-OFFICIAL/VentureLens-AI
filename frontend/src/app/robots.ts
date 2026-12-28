import type { MetadataRoute } from "next";

export const dynamic = "force-dynamic";

export default function robots(): MetadataRoute.Robots {
  const site = process.env.APP_URL || "http://localhost:3000";
  return { rules: { userAgent: "*", disallow: ["/dashboard", "/api"] }, sitemap: new URL("/sitemap.xml", site).href };
}
