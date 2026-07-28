import Link from "next/link";
import { AnalyticsEvent } from "@/components/analytics-event";
import { ArrowIcon, BookIcon, CheckIcon, ShieldIcon, SparkIcon } from "@/components/icons";
import { Brand } from "@/components/brand";
import { weeklyProgress } from "@/lib/preview-data";

export default function LandingPage() {
  return (
    <main className="site-shell marketing-shell" id="main-content">
      <AnalyticsEvent name="homepage_viewed" />
      <nav className="topbar container" aria-label="Primary navigation">
        <Brand />
        <div className="nav-links"><a href="#how">How it works</a><a href="#trust">Why trust it</a></div>
        <Link className="button button-ghost" href="/dashboard">Open dashboard</Link>
      </nav>

      <section className="hero container">
        <div className="hero-copy">
          <div className="eyebrow"><span><SparkIcon /></span> Evidence-grounded coaching</div>
          <h1>Train smarter.<br/><em>Know why.</em></h1>
          <p>A no-account educational coaching demo that uses the preferences you choose, explains its limits, and shows evidence metadata when trusted sources support an answer.</p>
          <div className="hero-actions">
            <Link className="button button-primary" href="/onboarding">Set up my AI coach <ArrowIcon /></Link>
            <Link className="button button-secondary" href="/dashboard">Open the demo dashboard</Link>
          </div>
          <div className="trust-row"><span><CheckIcon /> No public account</span><span><CheckIcon /> Visible citations</span><span><CheckIcon /> Safety-first limits</span></div>
        </div>

        <div className="hero-visual" aria-label="Sample GymCoachAI dashboard preview">
          <div className="glow glow-one"/><div className="glow glow-two"/>
          <div className="phone-card">
            <div className="phone-top"><Brand compact/><span className="status-dot">Sample plan</span></div>
            <p className="muted">Today&apos;s evidence-checked session</p>
            <h2>Upper-body strength</h2>
            <div className="readiness-card">
              <div className="ring"><strong>82</strong><span>ready</span></div>
              <div><span className="pill">High readiness</span><h3>Push day</h3><p>45 min · 6 exercises</p></div>
            </div>
            <div className="workout-cta">Illustrative session preview <ArrowIcon /></div>
            <div className="mini-grid">
              <div><span>Workouts this week</span><strong>{weeklyProgress.workoutsCompleted}/{weeklyProgress.workoutsPlanned}</strong></div>
              <div><span>Training time</span><strong>{weeklyProgress.trainingHours} h</strong></div>
            </div>
          </div>
          <div className="floating-note note-one evidence-note"><BookIcon/><div><strong>Evidence display</strong><span>Illustrative preview</span></div><i aria-hidden="true" /></div>
          <div className="floating-note note-two"><CheckIcon/><div><strong>Plan adapted</strong><span>Based on recovery</span></div></div>
        </div>
      </section>

      <section className="proof-strip" aria-label="Demo trust model"><div className="container proof-grid"><div><strong>25-source</strong><span>reviewed research catalog</span></div><div><strong>Page-level</strong><span>source metadata when indexed</span></div><div><strong>No account</strong><span>stored here; sent only with coach requests</span></div><div><strong>Safety-first</strong><span>local gates before paid providers</span></div></div></section>

      <section className="section container" id="how">
        <div className="section-heading"><span className="kicker">Built around you</span><h2>Less guessing. More progress.</h2><p>GymCoachAI reduces the friction between wanting to train and knowing exactly what to do next.</p></div>
        <div className="feature-grid">
          <article className="feature-card featured"><span className="icon-box"><SparkIcon/></span><h3>Your preferences, not a fake account</h3><p>Goals, experience, schedule and equipment can shape coaching after you save a browser-only profile.</p><div className="persona-chips"><span>3 days/week</span><span>Dumbbells</span><span>Beginner</span></div></article>
          <article className="feature-card"><span className="icon-box"><BookIcon/></span><h3>Evidence you can inspect</h3><p>Research answers include real source titles and page-level citations.</p></article>
          <article className="feature-card"><span className="icon-box"><CheckIcon/></span><h3>Adapts to real life</h3><p>Poor sleep or a short session? Your coach adjusts instead of judging.</p></article>
          <article className="feature-card"><span className="icon-box"><ShieldIcon/></span><h3>Safety before intensity</h3><p>Clear boundaries for pain, risky requests and unsupported claims.</p></article>
        </div>
      </section>

      <section className="section trust-section" id="trust"><div className="container trust-layout"><div><span className="kicker">Trust by design</span><h2>A coach that shows its work.</h2><p>Confidence should come from evidence, not a confident tone. GymCoachAI exposes registered source metadata, rejects unsupported citation labels, and admits when evidence or providers are unavailable.</p><Link className="text-link" href="/dashboard">Explore the dashboard <ArrowIcon/></Link></div><div className="source-card"><div className="source-head"><BookIcon/><div><strong>Evidence transparency</strong><span>What a supported answer can show</span></div><span className="verified">Designed in</span></div><p className="source-card-copy">Registered title, publisher, publication year, evidence type, and original PDF page are displayed only when the answer cites that source.</p><div className="citation"><span>No raw PDF passage exposed</span><span>Metadata only</span></div></div></div></section>

      <section className="cta-section container"><div><span className="kicker">Scholarship demo</span><h2>Set up coaching preferences in minutes.</h2><p>The public web demo does not create an account, log workouts, or replace medical or professional advice.</p></div><Link className="button button-light" href="/onboarding">Set up my coach <ArrowIcon/></Link></section>
      <footer className="footer container"><Brand/><p>GymCoachAI v1.4.1 · Lightweight public beta · Educational software, not medical care.</p><nav aria-label="Footer"><Link href="/privacy">Privacy</Link><Link href="/terms">Terms</Link><Link href="/dashboard#feedback">Feedback</Link><a href="https://github.com/Mubashir1922009/GymCoachAI-v1.4-public">GitHub</a></nav></footer>
    </main>
  );
}
