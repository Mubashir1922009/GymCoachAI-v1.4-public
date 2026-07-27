import type { CoachProfile } from "@/lib/coach-profile";

export type CoachSource = {
  label: string;
  kind: "research" | "web";
  title: string;
  publisher: string;
  publication_year: number | null;
  page_number: number | null;
  url: string;
  evidence_type: string;
  score: number | null;
};

export type ConversationTurn = {
  role: "user" | "assistant";
  content: string;
};

export type CoachRequest = {
  question: string;
  profile?: CoachProfile;
  workout_plan_summary?: string;
  recent_messages?: ConversationTurn[];
};

export type CoachResponse = {
  answer: string;
  route: string;
  safety_level: string;
  safety_categories: string[];
  sources: CoachSource[];
  error: string | null;
};

export type HealthResponse = {
  status: "ok" | "degraded";
  app_name: string;
  app_version: string;
  ai_provider_configured: boolean;
  web_search_configured: boolean;
  trusted_index_present: boolean;
};
