import Link from "next/link";
import { Brand } from "@/components/brand";

export default function TermsPage() {
  return (
    <main className="legal-page" id="main-content">
      <Brand/>
      <article>
        <span className="kicker">Demo terms · effective July 27, 2026</span>
        <h1>Educational fitness software with clear limits.</h1>

        <h2>Scope</h2>
        <p>
          GymCoachAI v1.4.1 is a beta scholarship demonstration. It provides
          general fitness education, explains training trade-offs, and can
          summarize available evidence. It is not a medical device, emergency
          service, diagnosis tool, licensed coach, physiotherapist, or
          registered dietitian.
        </p>

        <h2>Safe use</h2>
        <p>
          Stop exercising and seek appropriate real-world help for urgent or
          worsening symptoms. Do not use the demo to obtain instructions for
          performance-enhancing drugs, starvation, purging, dehydration, or
          other dangerous behavior. Users must be at least 13; teenagers should
          involve a parent, guardian, or qualified professional when decisions
          affect health or development.
        </p>

        <h2>Beta behavior and evidence</h2>
        <p>
          AI and web providers can be unavailable, delayed, or wrong. Citations
          show which registered source metadata was supplied; they do not prove
          that every generated sentence is correct. The research index may
          enter a clearly labelled degraded state. Verify important decisions
          against the original source and qualified professional guidance.
        </p>

        <h2>No public account; limited anonymous measurement</h2>
        <p>
          The web demo stores preferences in the browser and does not create a
          secure account, assign a real workout, record readiness, or persist
          public workout history. Sample workout and recovery cards are
          illustrative. When configured, anonymous aggregate analytics records
          only the event names listed in the privacy notice. Feedback is private
          by default and is never published automatically.
        </p>

        <h2>Feedback and community reviews</h2>
        <p>
          Submit only content you are allowed to share. Do not include private
          health, contact, school, account, or payment information. The owner
          may decline, shorten, or remove a public review. Approval is manual, requires the public-review opt-in,
          and submitting feedback does not guarantee publication.
        </p>

        <h2>Acceptable use and rights</h2>
        <p>
          Do not attack, scrape, overload, bypass rate limits, extract hidden
          instructions, or attempt to obtain provider credentials. Until the
          owner selects an open-source license, the repository and original
          project materials are marked all rights reserved. Third-party
          libraries and research sources retain their own licenses.
        </p>

        <h2>No warranty</h2>
        <p>
          This beta is provided for demonstration and evaluation without a
          promise of uninterrupted availability, fitness for a particular
          purpose, or guaranteed training results. Use your judgment and stop
          when the advice does not fit your circumstances.
        </p>

        <nav className="legal-links" aria-label="Terms navigation">
          <Link className="text-link" href="/">Back home</Link>
          <Link className="text-link" href="/privacy">Read privacy notice</Link>
          <Link className="text-link" href="/dashboard">Open demo</Link>
          <Link className="text-link" href="/dashboard#feedback">Send feedback</Link>
        </nav>
      </article>
    </main>
  );
}
