"use client";

import { useEffect } from "react";
import {
  trackAnalyticsEvent,
  type AnalyticsEventName,
} from "@/lib/analytics";

export function AnalyticsEvent({ name }: { name: AnalyticsEventName }) {
  useEffect(() => {
    trackAnalyticsEvent(name);
  }, [name]);

  return null;
}
