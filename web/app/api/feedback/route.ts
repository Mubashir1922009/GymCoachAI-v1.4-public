import { createHash } from "node:crypto";
import { NextResponse } from "next/server";
import {
  feedbackCategories,
  type FeedbackCategory,
  type FeedbackRequest,
  type FeedbackResponse,
} from "@/lib/feedback-contracts";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BODY_BYTES = 8 * 1024;
const WINDOW_MS = 10 * 60 * 1_000;
const MAX_SUBMISSIONS_PER_WINDOW = 3;
const FORMSPREE_TIMEOUT_MS = 8_000;
const formIdPattern = /^[A-Za-z0-9]{6,40}$/;
const htmlLike = /<\/?[a-z][^>]*>/i;
const allowedCategories = new Set<string>(feedbackCategories);
const allowedInputKeys = new Set([
  "rating",
  "category",
  "comment",
  "display_name",
  "allow_public_review",
]);

type RateBucket = { startedAt: number; count: number };
type FeedbackGlobal = typeof globalThis & {
  __gymcoachFeedbackBuckets?: Map<string, RateBucket>;
};

const feedbackGlobal = globalThis as FeedbackGlobal;
const feedbackBuckets = feedbackGlobal.__gymcoachFeedbackBuckets
  ?? new Map<string, RateBucket>();
feedbackGlobal.__gymcoachFeedbackBuckets = feedbackBuckets;

function response(message: string, status: number, ok = false) {
  const body: FeedbackResponse = { ok, message };
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

function cleanPlainText(value: unknown, maxLength: number): string | null {
  if (typeof value !== "string") return null;
  const cleaned = value
    .replace(/[\u0000-\u001f\u007f]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (cleaned.length > maxLength || htmlLike.test(cleaned)) return null;
  return cleaned;
}

function safeClientBucket(request: Request): string {
  const forwarded = process.env.VERCEL === "1"
    ? request.headers.get("x-forwarded-for")?.split(",", 1)[0].trim()
    : "shared-local-preview";
  const source = forwarded && /^[A-Za-z0-9:._-]{1,120}$/.test(forwarded)
    ? forwarded
    : "shared-feedback-client";
  return createHash("sha256").update(source).digest("hex");
}

function rateLimited(bucketId: string, now = Date.now()): boolean {
  if (feedbackBuckets.size > 500) {
    for (const [key, bucket] of feedbackBuckets) {
      if (now - bucket.startedAt > WINDOW_MS) feedbackBuckets.delete(key);
    }
  }

  const current = feedbackBuckets.get(bucketId);
  if (!current || now - current.startedAt > WINDOW_MS) {
    feedbackBuckets.set(bucketId, { startedAt: now, count: 1 });
    return false;
  }
  if (current.count >= MAX_SUBMISSIONS_PER_WINDOW) return true;
  current.count += 1;
  feedbackBuckets.set(bucketId, current);
  return false;
}

function parseFeedback(value: unknown): FeedbackRequest | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const record = value as Record<string, unknown>;
  if (Object.keys(record).some((key) => !allowedInputKeys.has(key))) return null;

  const rawRating = record.rating;
  const rating = rawRating === null || rawRating === undefined || rawRating === ""
    ? null
    : typeof rawRating === "number"
      ? rawRating
      : Number.NaN;
  const category = typeof record.category === "string" ? record.category : "";
  const comment = cleanPlainText(record.comment ?? "", 1_000);
  const displayName = cleanPlainText(record.display_name ?? "", 60);
  const allowPublicReview = record.allow_public_review === true;

  if (
    (rating !== null && (!Number.isInteger(rating) || rating < 1 || rating > 5))
    || !allowedCategories.has(category)
    || comment === null
    || displayName === null
    || (rating === null && !comment)
  ) {
    return null;
  }

  return {
    rating,
    category: category as FeedbackCategory,
    comment,
    display_name: displayName,
    allow_public_review: allowPublicReview,
  };
}

export async function POST(request: Request) {
  const contentType = request.headers.get("content-type")?.toLowerCase() || "";
  if (!contentType.startsWith("application/json")) {
    return response("Feedback must be sent as JSON.", 415);
  }

  const origin = request.headers.get("origin");
  if (origin && origin !== new URL(request.url).origin) {
    return response("Cross-origin feedback is not accepted.", 403);
  }

  const declaredLength = Number(request.headers.get("content-length") || "0");
  if (
    !Number.isFinite(declaredLength)
    || declaredLength < 0
    || declaredLength > MAX_BODY_BYTES
  ) {
    return response("The feedback submission is too large.", 413);
  }

  let payload: unknown;
  try {
    const rawBody = await request.text();
    if (new TextEncoder().encode(rawBody).byteLength > MAX_BODY_BYTES) {
      return response("The feedback submission is too large.", 413);
    }
    payload = JSON.parse(rawBody);
  } catch {
    return response("Please send valid feedback.", 400);
  }

  const feedback = parseFeedback(payload);
  if (!feedback) {
    return response(
      "Add a 1–5 rating or a comment, use a valid category, and remove HTML-like text.",
      400,
    );
  }

  if (rateLimited(safeClientBucket(request))) {
    return response("Too many feedback submissions. Please wait and try again.", 429);
  }

  const formId = process.env.FORMSPREE_FORM_ID?.trim() || "";
  if (!formIdPattern.test(formId)) {
    return response("Feedback collection is not configured yet.", 503);
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), FORMSPREE_TIMEOUT_MS);
  try {
    const upstream = await fetch(`https://formspree.io/f/${formId}`, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(feedback),
      cache: "no-store",
      signal: controller.signal,
    });

    if (!upstream.ok) {
      return response("Feedback could not be delivered right now.", 503);
    }
    return response("Thanks — your feedback was sent for private review.", 200, true);
  } catch {
    return response("Feedback could not be delivered right now.", 503);
  } finally {
    clearTimeout(timeout);
  }
}
