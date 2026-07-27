import { NextResponse } from "next/server";
import { backendProxyToken, backendUrl } from "@/lib/backend";
import type {
  CoachRequest,
  CoachResponse,
  CoachSource,
  ConversationTurn,
} from "@/lib/coach-contracts";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const REQUEST_TIMEOUT_MS = 95_000;
const MAX_REQUEST_BODY_BYTES = 32 * 1024;

function publicError(message: string, status: number) {
  return NextResponse.json(
    { detail: message },
    { status, headers: { "Cache-Control": "no-store" } },
  );
}

function cleanConversation(value: unknown): ConversationTurn[] | null {
  if (value === undefined) return [];
  if (!Array.isArray(value) || value.length > 8) return null;

  const turns: ConversationTurn[] = [];
  for (const item of value) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      return null;
    }
    const role = "role" in item ? item.role : undefined;
    const rawContent = "content" in item ? item.content : undefined;
    if (
      (role !== "user" && role !== "assistant")
      || typeof rawContent !== "string"
    ) {
      return null;
    }
    const content = rawContent.trim();
    if (!content || content.length > 2_000) return null;
    turns.push({ role, content });
  }
  return turns;
}

function safeClientId(request: Request): string {
  // Vercel overwrites X-Forwarded-For to prevent client spoofing. Outside that
  // trusted edge, use one shared bucket instead of blessing caller input.
  if (process.env.VERCEL !== "1") return "shared-demo-client";
  const candidate = (
    request.headers.get("x-forwarded-for") || "shared-demo-client"
  ).split(",", 1)[0].trim();
  return /^[A-Za-z0-9:._-]{1,120}$/.test(candidate)
    ? candidate
    : "shared-demo-client";
}

function safeSource(value: unknown): CoachSource | null {
  if (typeof value !== "object" || value === null) return null;
  const item = value as Record<string, unknown>;
  const kind = item.kind === "research" || item.kind === "web" ? item.kind : null;
  const label = String(item.label ?? "").trim().slice(0, 30);
  const title = String(item.title ?? "").trim().slice(0, 300);
  if (!kind || !/^(RAG|WEB) \d+$/i.test(label) || !title) return null;

  let url = "";
  if (item.url) {
    try {
      const parsed = new URL(String(item.url));
      if (parsed.protocol === "https:" && !parsed.username && !parsed.password) {
        url = parsed.toString();
      }
    } catch {
      url = "";
    }
  }

  return {
    label,
    kind,
    title,
    publisher: String(item.publisher ?? "").trim().slice(0, 200),
    publication_year: Number.isInteger(item.publication_year)
      ? Number(item.publication_year)
      : null,
    page_number: Number.isInteger(item.page_number)
      ? Number(item.page_number)
      : null,
    url,
    evidence_type: String(item.evidence_type ?? "").trim().slice(0, 100),
    score: typeof item.score === "number" && item.score >= 0 && item.score <= 1
      ? item.score
      : null,
  };
}

function safeCoachResponse(value: unknown): CoachResponse | null {
  if (typeof value !== "object" || value === null) return null;
  const item = value as Record<string, unknown>;
  const answer = typeof item.answer === "string"
    ? item.answer.trim().slice(0, 20_000)
    : "";
  if (!answer) return null;
  const rawSources = Array.isArray(item.sources) ? item.sources : [];
  return {
    answer,
    route: String(item.route ?? "direct").trim().slice(0, 40) || "direct",
    safety_level: String(item.safety_level ?? "standard").trim().slice(0, 40) || "standard",
    safety_categories: Array.isArray(item.safety_categories)
      ? item.safety_categories
        .map((entry) => String(entry).trim().slice(0, 100))
        .filter(Boolean)
        .slice(0, 20)
      : [],
    sources: rawSources.flatMap((entry) => {
      const source = safeSource(entry);
      return source ? [source] : [];
    }).slice(0, 10),
    error: typeof item.error === "string"
      ? item.error.trim().slice(0, 300) || null
      : null,
  };
}

export async function POST(request: Request) {
  const contentType = request.headers.get("content-type")?.toLowerCase() || "";
  if (!contentType.startsWith("application/json")) {
    return publicError("The coaching endpoint accepts JSON requests only.", 415);
  }

  const origin = request.headers.get("origin");
  if (origin && origin !== new URL(request.url).origin) {
    return publicError("Cross-origin coaching requests are not accepted.", 403);
  }

  const declaredLength = Number(request.headers.get("content-length") || "0");
  if (
    !Number.isFinite(declaredLength)
    || declaredLength < 0
    || declaredLength > MAX_REQUEST_BODY_BYTES
  ) {
    return publicError("The coaching request is too large.", 413);
  }

  let payload: unknown;
  try {
    const rawBody = await request.text();
    if (new TextEncoder().encode(rawBody).byteLength > MAX_REQUEST_BODY_BYTES) {
      return publicError("The coaching request is too large.", 413);
    }
    payload = JSON.parse(rawBody);
  } catch {
    return publicError("Please send a valid coaching question.", 400);
  }

  const record = typeof payload === "object" && payload !== null
    ? payload as Record<string, unknown>
    : {};
  const question = typeof record.question === "string"
    ? record.question.trim()
    : "";
  const rawWorkoutPlanSummary = record.workout_plan_summary;
  const workoutPlanSummary = typeof rawWorkoutPlanSummary === "string"
    ? rawWorkoutPlanSummary.trim()
    : "";
  const recentMessages = cleanConversation(record.recent_messages);

  if (!question || question.length > 2_000) {
    return publicError("Your question must contain between 1 and 2,000 characters.", 400);
  }
  if (
    (rawWorkoutPlanSummary !== undefined && typeof rawWorkoutPlanSummary !== "string")
    || workoutPlanSummary.length > 2_000
  ) {
    return publicError("The workout context was not valid.", 400);
  }
  if (recentMessages === null) {
    return publicError("The recent conversation was not valid.", 400);
  }
  if (
    record.profile !== undefined
    && (
      typeof record.profile !== "object"
      || record.profile === null
      || Array.isArray(record.profile)
    )
  ) {
    return publicError("The coaching profile was not valid.", 400);
  }

  const backendPayload: CoachRequest = {
    question,
    ...(workoutPlanSummary ? { workout_plan_summary: workoutPlanSummary } : {}),
    ...(typeof record.profile === "object" && record.profile !== null
      ? { profile: record.profile as CoachRequest["profile"] }
      : {}),
    recent_messages: recentMessages,
  };

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const proxyToken = backendProxyToken();
    const response = await fetch(backendUrl("/api/v1/coach"), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...(proxyToken ? { "X-GymCoach-Proxy-Token": proxyToken } : {}),
        "X-GymCoach-Client-Id": safeClientId(request),
      },
      body: JSON.stringify(backendPayload),
      cache: "no-store",
      signal: controller.signal,
    });

    if (!response.ok) {
      return publicError(
        response.status === 422
          ? "The coaching profile or question was not accepted. Review the profile and try again."
          : "The coaching service is unavailable right now.",
        response.status >= 500 ? 503 : response.status,
      );
    }

    const result = safeCoachResponse(await response.json());
    if (!result) {
      return publicError("The coaching service returned an invalid response.", 503);
    }
    return NextResponse.json(result, {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  } catch (error) {
    const timedOut = error instanceof Error && error.name === "AbortError";
    return publicError(
      timedOut
        ? "The coaching request took too long. Please try again."
        : "The coaching service could not be reached.",
      timedOut ? 504 : 503,
    );
  } finally {
    clearTimeout(timeout);
  }
}
