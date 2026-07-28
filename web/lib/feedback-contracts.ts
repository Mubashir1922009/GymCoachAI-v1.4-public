export const feedbackCategories = [
  "general_feedback",
  "bug_report",
  "feature_request",
  "coaching_quality",
] as const;

export type FeedbackCategory = (typeof feedbackCategories)[number];

export type FeedbackRequest = {
  rating: number | null;
  category: FeedbackCategory;
  comment: string;
  display_name: string;
  allow_public_review: boolean;
};

export type FeedbackResponse = {
  ok: boolean;
  message: string;
};

export const feedbackCategoryLabels: Record<FeedbackCategory, string> = {
  general_feedback: "General feedback",
  bug_report: "Bug report",
  feature_request: "Feature request",
  coaching_quality: "Coaching quality",
};
