import type { Metadata, Viewport } from "next";
import Script from "next/script";
import "./globals.css";
import "./critical-fixes.css";

export const metadata: Metadata = {
  title: "GymCoachAI v1.4.1 — Lightweight public beta",
  description: "A no-account educational fitness coaching demo with visible evidence, private feedback, and privacy-safe analytics.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

function analyticsConfig(): { scriptUrl: string; websiteId: string } | null {
  const scriptUrl = process.env.NEXT_PUBLIC_UMAMI_SCRIPT_URL?.trim() || "";
  const websiteId = process.env.NEXT_PUBLIC_UMAMI_WEBSITE_ID?.trim() || "";
  if (!scriptUrl || !/^[0-9a-f-]{20,64}$/i.test(websiteId)) return null;

  try {
    const parsed = new URL(scriptUrl);
    if (parsed.protocol !== "https:" || parsed.username || parsed.password) return null;
    return { scriptUrl: parsed.toString(), websiteId };
  } catch {
    return null;
  }
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const analytics = analyticsConfig();
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main-content">Skip to main content</a>
        {children}
        {analytics ? (
          <Script
            data-auto-track="false"
            data-do-not-track="true"
            data-exclude-hash="true"
            data-exclude-search="true"
            data-website-id={analytics.websiteId}
            src={analytics.scriptUrl}
            strategy="afterInteractive"
          />
        ) : null}
      </body>
    </html>
  );
}
