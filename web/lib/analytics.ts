"use client";

export const analyticsEvents = [
  "homepage_viewed",
  "onboarding_started",
  "onboarding_completed",
  "dashboard_viewed",
  "coach_question_submitted",
  "coach_answer_succeeded",
  "coach_answer_failed",
  "evidence_panel_opened",
  "feedback_form_opened",
  "feedback_submitted",
] as const;

export type AnalyticsEventName = (typeof analyticsEvents)[number];

const allowedEvents = new Set<string>(analyticsEvents);

declare global {
  interface Window {
    umami?: {
      track: (eventName: string) => void;
    };
  }
}

export function trackAnalyticsEvent(eventName: AnalyticsEventName): void {
  if (typeof window === "undefined" || !allowedEvents.has(eventName)) return;
  try {
    if (window.umami) {
      window.umami.track(eventName);
      return;
    }
    window.setTimeout(() => {
      try {
        window.umami?.track(eventName);
      } catch {
        // Analytics must never interrupt the product experience.
      }
    }, 1_500);
  } catch {
    // Analytics must never interrupt the product experience.
  }
}
