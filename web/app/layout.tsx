import type { Metadata, Viewport } from "next";
import "./globals.css";
import "./critical-fixes.css";

export const metadata: Metadata = {
  title: "GymCoachAI v1.4 — Public beta scholarship demo",
  description: "A no-account educational fitness coaching demo with visible evidence and deterministic safety boundaries.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main-content">Skip to main content</a>
        {children}
      </body>
    </html>
  );
}
