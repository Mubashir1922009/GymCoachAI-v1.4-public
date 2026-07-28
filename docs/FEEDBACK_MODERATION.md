# GymCoachAI feedback and review moderation

GymCoachAI v1.4.1 collects feedback privately and never publishes a submission automatically.

## Private feedback flow

1. Create a free Formspree form and store its identifier only as `FORMSPREE_FORM_ID` in the Vercel project environment.
2. The browser submits feedback to the same-origin Next.js route at `/api/feedback`.
3. The route validates and rate-limits the request, then sends only `rating`, `category`, `comment`, `display_name`, and the explicit `allow_public_review` choice to Formspree.
4. Review submissions privately in Formspree or the linked notification inbox.
5. Never copy email addresses, request metadata, profile data, body data, health information, chat text, workout details, or other private information into a public review.

The free Formspree tier has submission and retention limits. Verify current limits before launch and keep any long-term records outside the application only when appropriate and consented.

## Approving a public review

Only add a review when `allow_public_review` is `true`, after reading the submission and confirming that it contains no identifying or sensitive information. A manually approved review may use `Anonymous user` when the submitter opted in but left the display name blank.

Edit `web/data/approved_reviews.json` and add an object using only:

```json
{
  "display_name": "Student tester",
  "rating": 5,
  "category": "general_feedback",
  "review": "The evidence panel made the explanation easier to trust.",
  "approved_on": "2026-07-27"
}
```

Allowed categories are:

- `general_feedback`
- `bug_report`
- `feature_request`
- `coaching_quality`

The validator rejects unknown fields, invalid ratings, invalid dates, overlong values, and HTML-like content. Do not invent testimonials. Commit approved reviews through the normal pull-request and preview-deployment process so they can be checked before production.

## Removing a review

Delete the object from `web/data/approved_reviews.json`, run frontend checks, and deploy the change. The public application has no separate review database.
