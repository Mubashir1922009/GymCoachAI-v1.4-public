"use client";

import { FormEvent, useRef, useState } from "react";
import { ChatIcon, CheckIcon, SparkIcon } from "@/components/icons";
import { trackAnalyticsEvent } from "@/lib/analytics";
import {
  feedbackCategories,
  feedbackCategoryLabels,
  type FeedbackCategory,
  type FeedbackResponse,
} from "@/lib/feedback-contracts";
import { approvedReviews } from "@/lib/reviews";

const stars = [1, 2, 3, 4, 5] as const;

export function FeedbackPanel() {
  const [rating, setRating] = useState<number | null>(null);
  const [category, setCategory] = useState<FeedbackCategory>("general_feedback");
  const [comment, setComment] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [allowPublicReview, setAllowPublicReview] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [messageKind, setMessageKind] = useState<"success" | "error" | "">("");
  const openedTracked = useRef(false);

  function markOpened() {
    if (openedTracked.current) return;
    openedTracked.current = true;
    trackAnalyticsEvent("feedback_form_opened");
  }

  async function submitFeedback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    markOpened();
    if (rating === null && !comment.trim()) {
      setMessageKind("error");
      setMessage("Add a star rating or a short comment first.");
      return;
    }

    setSubmitting(true);
    setMessage("");
    setMessageKind("");
    try {
      const result = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          rating,
          category,
          comment: comment.trim(),
          display_name: displayName.trim(),
          allow_public_review: allowPublicReview,
        }),
      });
      const body = (await result.json()) as FeedbackResponse;
      if (!result.ok || !body.ok) throw new Error(body.message || "Feedback could not be sent.");

      setMessageKind("success");
      setMessage(body.message);
      setRating(null);
      setCategory("general_feedback");
      setComment("");
      setDisplayName("");
      setAllowPublicReview(false);
      trackAnalyticsEvent("feedback_submitted");
    } catch (error) {
      setMessageKind("error");
      setMessage(error instanceof Error ? error.message : "Feedback could not be sent.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="feedback-panel" id="feedback">
      <div className="feedback-intro">
        <span className="feedback-icon" aria-hidden="true"><ChatIcon /></span>
        <div>
          <span className="kicker">Help shape the next release</span>
          <h2>Tell us what worked — and what did not.</h2>
          <p>
            Feedback is delivered privately for review. GymCoachAI never attaches
            your chat, profile, workout data, or health information.
          </p>
        </div>
      </div>

      <div className="feedback-layout">
        <form className="feedback-form" onSubmit={submitFeedback} onFocus={markOpened}>
          <fieldset className="star-rating">
            <legend>Rating (optional)</legend>
            <div role="radiogroup" aria-label="Feedback rating">
              {stars.map((star) => (
                <button
                  aria-checked={rating === star}
                  aria-label={`${star} star${star === 1 ? "" : "s"}`}
                  className={rating !== null && star <= rating ? "selected" : ""}
                  key={star}
                  onClick={() => setRating(star)}
                  role="radio"
                  type="button"
                >
                  <span aria-hidden="true">★</span>
                </button>
              ))}
              {rating !== null ? (
                <button className="clear-rating" onClick={() => setRating(null)} type="button">Clear</button>
              ) : null}
            </div>
          </fieldset>

          <label>
            <span>Category</span>
            <select value={category} onChange={(event) => setCategory(event.target.value as FeedbackCategory)}>
              {feedbackCategories.map((item) => (
                <option key={item} value={item}>{feedbackCategoryLabels[item]}</option>
              ))}
            </select>
          </label>

          <label>
            <span>Comment (optional)</span>
            <textarea
              maxLength={1_000}
              onChange={(event) => setComment(event.target.value)}
              placeholder="What should we keep, fix, or build next?"
              rows={5}
              value={comment}
            />
            <small>{comment.length}/1,000</small>
          </label>

          <label>
            <span>Display name (optional)</span>
            <input
              maxLength={60}
              onChange={(event) => setDisplayName(event.target.value)}
              placeholder="e.g. Student tester"
              value={displayName}
            />
            <small>Leave this blank to submit feedback without a public display name.</small>
          </label>

          <label className="feedback-consent">
            <input
              checked={allowPublicReview}
              onChange={(event) => setAllowPublicReview(event.target.checked)}
              type="checkbox"
            />
            <span>GymCoachAI may quote my rating, comment, and display name in a manually approved public review. Nothing is published automatically.</span>
          </label>

          <button className="button button-primary feedback-submit" disabled={submitting} type="submit">
            {submitting ? "Sending…" : "Send feedback"}
          </button>

          <p className={`feedback-status ${messageKind}`} role={messageKind === "error" ? "alert" : "status"}>
            {message || "Do not include contact details, medical records, or other private information."}
          </p>
        </form>

        <div className="community-reviews" aria-labelledby="community-reviews-title">
          <div className="community-reviews-head">
            <SparkIcon />
            <div>
              <span className="kicker">Moderated community feedback</span>
              <h3 id="community-reviews-title">Real reviews, manually approved.</h3>
            </div>
          </div>

          {approvedReviews.length ? (
            <div className="review-list">
              {approvedReviews.map((review) => (
                <article key={`${review.display_name}-${review.approved_on}-${review.review}`}>
                  <div className="review-meta">
                    <strong>{review.display_name}</strong>
                    <span aria-label={`${review.rating} out of 5 stars`}>{"★".repeat(review.rating)}{"☆".repeat(5 - review.rating)}</span>
                  </div>
                  <p>{review.review}</p>
                  <small>{feedbackCategoryLabels[review.category]} · Approved {review.approved_on}</small>
                </article>
              ))}
            </div>
          ) : (
            <div className="empty-reviews">
              <CheckIcon />
              <strong>No community reviews yet — be the first to share feedback.</strong>
              <p>Nothing is published automatically. The owner reviews every submission before any quote appears here.</p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
