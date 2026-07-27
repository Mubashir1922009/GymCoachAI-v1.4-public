export type GoalName =
  | "general_fitness"
  | "muscle_gain"
  | "fat_loss"
  | "strength"
  | "endurance";

export type ExperienceName = "beginner" | "intermediate" | "advanced";
export type CommunicationStyle = "balanced" | "direct" | "supportive";
export type DetailLevel = "brief" | "standard" | "detailed";
export type MotivationStyle = "encouraging" | "accountability" | "analytical";
export type ConfidenceLevel = "low" | "medium" | "high";

export type CoachProfile = {
  name: string;
  age: number | null;
  goal: GoalName;
  experience_level: ExperienceName;
  training_days_per_week: number;
  session_minutes: number;
  equipment: string[];
  limitations: string[];
  notes: string;
  communication_style: CommunicationStyle;
  detail_level: DetailLevel;
  motivation_style: MotivationStyle;
  confidence_level: ConfidenceLevel;
  consistency_barrier: string;
};

export const COACH_PROFILE_STORAGE_KEY = "gymcoachai.coach-profile.v1";

export const defaultCoachProfile: CoachProfile = {
  name: "",
  age: null,
  goal: "general_fitness",
  experience_level: "beginner",
  training_days_per_week: 3,
  session_minutes: 60,
  equipment: [],
  limitations: [],
  notes: "",
  communication_style: "balanced",
  detail_level: "standard",
  motivation_style: "encouraging",
  confidence_level: "medium",
  consistency_barrier: "",
};

function clampInteger(value: unknown, minimum: number, maximum: number, fallback: number): number {
  const parsed = Number.parseInt(String(value ?? ""), 10);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.max(minimum, Math.min(maximum, parsed));
}

function cleanText(value: unknown, maximum: number): string {
  return String(value ?? "").trim().slice(0, maximum);
}

function cleanList(value: unknown): string[] {
  const raw = Array.isArray(value) ? value : String(value ?? "").split(",");
  const seen = new Set<string>();
  const result: string[] = [];
  for (const item of raw) {
    const cleaned = cleanText(item, 100);
    const key = cleaned.toLowerCase();
    if (!cleaned || seen.has(key)) continue;
    seen.add(key);
    result.push(cleaned);
    if (result.length >= 30) break;
  }
  return result;
}

function choice<T extends string>(value: unknown, allowed: readonly T[], fallback: T): T {
  const cleaned = cleanText(value, 50) as T;
  return allowed.includes(cleaned) ? cleaned : fallback;
}

export function normaliseCoachProfile(value: unknown): CoachProfile {
  const raw = typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
  const rawAge = raw.age;
  const age = rawAge === null || rawAge === undefined || rawAge === ""
    ? null
    : clampInteger(rawAge, 13, 100, 18);

  return {
    name: cleanText(raw.name, 80),
    age,
    goal: choice(raw.goal, ["general_fitness", "muscle_gain", "fat_loss", "strength", "endurance"] as const, "general_fitness"),
    experience_level: choice(raw.experience_level, ["beginner", "intermediate", "advanced"] as const, "beginner"),
    training_days_per_week: clampInteger(raw.training_days_per_week, 1, 7, 3),
    session_minutes: clampInteger(raw.session_minutes, 15, 180, 60),
    equipment: cleanList(raw.equipment),
    limitations: cleanList(raw.limitations),
    notes: cleanText(raw.notes, 1000),
    communication_style: choice(raw.communication_style, ["balanced", "direct", "supportive"] as const, "balanced"),
    detail_level: choice(raw.detail_level, ["brief", "standard", "detailed"] as const, "standard"),
    motivation_style: choice(raw.motivation_style, ["encouraging", "accountability", "analytical"] as const, "encouraging"),
    confidence_level: choice(raw.confidence_level, ["low", "medium", "high"] as const, "medium"),
    consistency_barrier: cleanText(raw.consistency_barrier, 300),
  };
}

export function readCoachProfile(): CoachProfile | null {
  if (typeof window === "undefined") return null;
  try {
    const stored = window.localStorage.getItem(COACH_PROFILE_STORAGE_KEY);
    return stored ? normaliseCoachProfile(JSON.parse(stored)) : null;
  } catch {
    return null;
  }
}

export function writeCoachProfile(profile: CoachProfile): boolean {
  if (typeof window === "undefined") return false;
  try {
    window.localStorage.setItem(
      COACH_PROFILE_STORAGE_KEY,
      JSON.stringify(normaliseCoachProfile(profile)),
    );
    return true;
  } catch {
    return false;
  }
}

export function removeCoachProfile(): boolean {
  if (typeof window === "undefined") return false;
  try {
    window.localStorage.removeItem(COACH_PROFILE_STORAGE_KEY);
    return true;
  } catch {
    return false;
  }
}
