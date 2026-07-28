import rawReviews from "@/data/approved_reviews.json";
import {
  feedbackCategories,
  type FeedbackCategory,
} from "@/lib/feedback-contracts";

export type ApprovedReview = {
  display_name: string;
  rating: number;
  category: FeedbackCategory;
  review: string;
  approved_on: string;
};

const allowedKeys = new Set([
  "display_name",
  "rating",
  "category",
  "review",
  "approved_on",
]);
const allowedCategories = new Set<string>(feedbackCategories);
const htmlLike = /<\/?[a-z][^>]*>/i;

function cleanText(value: unknown, maxLength: number): string {
  if (typeof value !== "string") return "";
  const cleaned = value.replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
  if (!cleaned || cleaned.length > maxLength || htmlLike.test(cleaned)) return "";
  return cleaned;
}

function safeReview(value: unknown): ApprovedReview | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const record = value as Record<string, unknown>;
  if (Object.keys(record).some((key) => !allowedKeys.has(key))) return null;

  const displayName = cleanText(record.display_name, 60);
  const review = cleanText(record.review, 500);
  const rating = Number(record.rating);
  const category = typeof record.category === "string" ? record.category : "";
  const approvedOn = typeof record.approved_on === "string" ? record.approved_on : "";

  if (
    !displayName
    || !review
    || !Number.isInteger(rating)
    || rating < 1
    || rating > 5
    || !allowedCategories.has(category)
    || !/^\d{4}-\d{2}-\d{2}$/.test(approvedOn)
  ) {
    return null;
  }

  return {
    display_name: displayName,
    review,
    rating,
    category: category as FeedbackCategory,
    approved_on: approvedOn,
  };
}

export const approvedReviews: ApprovedReview[] = Array.isArray(rawReviews)
  ? rawReviews.flatMap((item) => {
      const review = safeReview(item);
      return review ? [review] : [];
    })
  : [];
