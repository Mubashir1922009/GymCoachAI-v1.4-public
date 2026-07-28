import type { NextConfig } from "next";

function analyticsOrigin(): string {
  const configured = process.env.NEXT_PUBLIC_UMAMI_SCRIPT_URL?.trim() || "";
  if (!configured) return "";
  try {
    const parsed = new URL(configured);
    return parsed.protocol === "https:" && !parsed.username && !parsed.password
      ? parsed.origin
      : "";
  } catch {
    return "";
  }
}

const umamiOrigin = analyticsOrigin();
const scriptSources = ["'self'", "'unsafe-inline'", umamiOrigin].filter(Boolean).join(" ");
const umamiCollectorOrigin = umamiOrigin === "https://cloud.umami.is"
  ? "https://gateway.umami.is"
  : "";
const connectSources = ["'self'", umamiOrigin, umamiCollectorOrigin]
  .filter(Boolean)
  .join(" ");

const contentSecurityPolicy = [
  "default-src 'self'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  "object-src 'none'",
  `script-src ${scriptSources}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self'",
  `connect-src ${connectSources}`,
  "manifest-src 'self'",
].join("; ");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  async headers() {
    const headers = [
      { key: "Content-Security-Policy", value: contentSecurityPolicy },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
      {
        key: "Permissions-Policy",
        value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
      },
    ];
    if (process.env.NODE_ENV === "production") {
      headers.push({
        key: "Strict-Transport-Security",
        value: "max-age=31536000; includeSubDomains",
      });
    }
    return [{ source: "/(.*)", headers }];
  },
};

export default nextConfig;
