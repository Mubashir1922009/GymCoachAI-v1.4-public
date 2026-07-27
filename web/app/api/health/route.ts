import { NextResponse } from "next/server";
import { backendProxyToken, backendUrl } from "@/lib/backend";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5_000);
  try {
    const proxyToken = backendProxyToken();
    const response = await fetch(backendUrl("/api/v1/readiness"), {
      headers: {
        Accept: "application/json",
        ...(proxyToken ? { "X-GymCoach-Proxy-Token": proxyToken } : {}),
      },
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error("Health request failed.");
    }
    return NextResponse.json(await response.json(), {
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      {
        status: "degraded",
        app_name: "GymCoachAI",
        app_version: "unknown",
        ai_provider_configured: false,
        web_search_configured: false,
        trusted_index_present: false,
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  } finally {
    clearTimeout(timeout);
  }
}
