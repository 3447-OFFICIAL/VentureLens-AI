import type { Metadata } from "next";
import { IBM_Plex_Sans, Source_Serif_4 } from "next/font/google";
import "./globals.css";

const plex = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex" });
const serif = Source_Serif_4({ subsets: ["latin"], variable: "--font-source-serif" });

export const metadata: Metadata = {
  // Share previews need a full address. Set APP_URL when building for a real domain.
  metadataBase: new URL(process.env.APP_URL || "http://localhost:3000"),
  title: { default: "VentureLens AI", template: "%s · VentureLens AI" },
  description: "Evidence-gated diligence for venture funds",
  openGraph: { type: "website", siteName: "VentureLens AI", title: "VentureLens AI", description: "Evidence-gated diligence for venture funds" },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${plex.variable} ${serif.variable}`}>
      <body className="flex min-h-screen flex-col font-sans">{children}</body>
    </html>
  );
}
