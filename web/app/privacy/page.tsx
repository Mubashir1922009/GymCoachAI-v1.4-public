import Link from "next/link";
import { Brand } from "@/components/brand";

export default function PrivacyPage() {
  return (
    <main className="legal-page" id="main-content">
      <Brand/>
      <article>
        <span className="kicker">Privacy notice · effective July 27, 2026</span>
        <h1>A no-account demo with deliberately limited data.</h1>

        <h2>What stays in your browser</h2>
        <p>
          Coaching preferences are stored in your browser&apos;s local storage
          under a GymCoachAI-specific key. They remain until you delete the
          profile in onboarding, clear this site&apos;s browser data, or close a
          private browsing session. Conversation context is kept only in the
          current page session and is not restored after a refresh.
        </p>

        <h2>What a coaching request sends</h2>
        <p>
          A coaching request includes your question, the preferences you chose,
          the clearly labelled sample workout context, and a bounded window of
          recent messages. The public API removes the optional profile name
          before it prepares AI-provider context. The no-account web API does
          not save this payload to GymCoachAI&apos;s SQLite database.
        </p>

        <h2>Feedback</h2>
        <p>
          The feedback form sends only the rating, selected category, optional
          comment, optional display name, and your explicit public-review consent choice. It does not attach
          chat history, AI answers, browser profile data, workouts, body
          measurements, health information, contact details, request headers,
          or your IP address. Feedback is delivered privately through Formspree
          and is subject to that service&apos;s retention and account limits.
        </p>
        <p>
          Feedback is never published automatically. A review appears in the
          community section only when you opted in, the owner manually approves a limited
          public quote, and the quote is added to the reviewed static file. Do not include
          identifying or sensitive information in feedback.
        </p>

        <h2>Privacy-safe analytics</h2>
        <p>
          When configured, GymCoachAI uses Umami for anonymous aggregate events tied to the current page route:
          homepage viewed, onboarding started or completed, dashboard viewed,
          coach question submitted, coach answer succeeded or failed, evidence
          panel opened, feedback form opened, and feedback submitted. No event
          properties are sent.
        </p>
        <p>
          GymCoachAI does not send chat text, AI answers, names, profile fields,
          workout information, body measurements, health information, precise
          location, advertising identifiers, provider payloads, or credentials
          to analytics. The tracker is configured without cookies, respects Do
          Not Track, excludes URL query strings and hashes, and fails silently
          when unavailable. Umami can still provide aggregate browser, device,
          and country-level reporting from normal request metadata.
        </p>

        <h2>External processing</h2>
        <p>
          OpenRouter and the selected model provider can process normal coaching
          requests. Tavily is contacted only for genuinely current web research.
          Approved local research retrieval stays on the backend, and the
          browser receives cited source metadata rather than raw PDF passages.
          Those services apply their own privacy and retention terms.
        </p>

        <h2>Operational data and deletion</h2>
        <p>
          Hosting platforms may retain limited request, error, security, and
          traffic metadata. GymCoachAI is designed not to log full prompts,
          profile fields, provider responses, or credentials. Delete the
          browser profile from onboarding and clear the conversation from the
          coach panel. There is no public GymCoachAI account or server-side user
          record to delete in this demo.
        </p>

        <h2>Use less sensitive information</h2>
        <p>
          Do not submit medical records, contact details, school records,
          passwords, payment data, or other identifying information. Users aged
          13–17 should use the demo with a parent or guardian&apos;s awareness.
          The service is educational and is not medical or emergency care.
        </p>

        <p>
          For a privacy concern, open a non-sensitive issue in the project
          repository. Use the private security-reporting path described in
          <code> SECURITY.md</code> for a vulnerability; never post a secret in
          a public issue.
        </p>

        <nav className="legal-links" aria-label="Privacy navigation">
          <Link className="text-link" href="/">Back home</Link>
          <Link className="text-link" href="/terms">Read demo terms</Link>
          <Link className="text-link" href="/onboarding">Manage browser profile</Link>
          <Link className="text-link" href="/dashboard#feedback">Send feedback</Link>
        </nav>
      </article>
    </main>
  );
}
