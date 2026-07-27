const DEFAULT_BACKEND_URL = "http://127.0.0.1:8000";

function isLocalHostname(hostname: string): boolean {
  return ["localhost", "127.0.0.1", "::1"].includes(hostname.toLowerCase());
}

export function backendBaseUrl(): string {
  const configured = process.env.GYMCOACH_API_URL?.trim();
  if (!configured && process.env.NODE_ENV === "production") {
    throw new Error("GYMCOACH_API_URL is required in production.");
  }

  const candidate = configured || DEFAULT_BACKEND_URL;
  let parsed: URL;
  try {
    parsed = new URL(candidate);
  } catch {
    throw new Error("GYMCOACH_API_URL must be a valid absolute URL.");
  }

  if (
    !["http:", "https:"].includes(parsed.protocol)
    || parsed.username
    || parsed.password
    || parsed.search
    || parsed.hash
  ) {
    throw new Error("GYMCOACH_API_URL contains an unsupported URL component.");
  }

  const insecureAllowed = process.env.GYMCOACH_ALLOW_INSECURE_BACKEND === "1";
  if (
    process.env.NODE_ENV === "production"
    && parsed.protocol !== "https:"
    && !isLocalHostname(parsed.hostname)
    && !insecureAllowed
  ) {
    throw new Error("The production backend URL must use HTTPS.");
  }

  return parsed.toString().replace(/\/+$/, "");
}

export function backendUrl(path: string): string {
  const safePath = path.startsWith("/") ? path : `/${path}`;
  return `${backendBaseUrl()}${safePath}`;
}

export function backendProxyToken(): string {
  const token = process.env.GYMCOACH_PROXY_SHARED_SECRET?.trim() || "";
  if (process.env.NODE_ENV === "production" && token.length < 32) {
    throw new Error(
      "GYMCOACH_PROXY_SHARED_SECRET must contain at least 32 characters in production.",
    );
  }
  return token;
}
