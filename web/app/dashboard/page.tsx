"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AnalyticsEvent } from "@/components/analytics-event";
import { Brand } from "@/components/brand";
import { FeedbackPanel } from "@/components/feedback-panel";
import {
  ArrowIcon,
  BookIcon,
  ChartIcon,
  ChatIcon,
  ClockIcon,
  DumbbellIcon,
  HomeIcon,
  SparkIcon,
} from "@/components/icons";
import { CoachPanel } from "@/components/coach-panel";
import { readCoachProfile, type CoachProfile } from "@/lib/coach-profile";
import { emptyDashboardProgress } from "@/lib/preview-data";

const activity = ["M", "T", "W", "T", "F", "S", "S"].map((day) => ({
  day,
  height: 0,
  state: "empty" as const,
}));

export default function DashboardPage() {
  const [profile, setProfile] = useState<CoachProfile | null | undefined>(
    undefined,
  );

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) setProfile(readCoachProfile());
    });
    return () => {
      active = false;
    };
  }, []);

  const profileLabel = profile === undefined
    ? "Checking browser profile"
    : profile
      ? "Coach profile ready"
      : "Preview mode";
  const profileDescription = profile === undefined
    ? "Reading browser storage"
    : profile
      ? "Preferences saved locally"
      : "No profile connected";
  const heading = profile === undefined
    ? "Loading your demo…"
    : profile
      ? "Your AI coach is set up."
      : "Ready to explore?";
  const profileNotice = profile === undefined
    ? "Checking for a profile saved in this browser"
    : profile
      ? "Coaching preferences loaded from this browser"
      : "No personal profile loaded";
  const profileAction = profile === undefined
    ? "Profile settings"
    : profile
      ? "Edit or delete profile"
      : "Set up your coach";

  return (
    <main className="app-shell authenticated-shell" id="main-content">
      <AnalyticsEvent name="dashboard_viewed" />
      <aside className="sidebar">
        <Brand />
        <nav className="side-nav" aria-label="Dashboard navigation">
          <Link className="active" aria-current="page" href="/dashboard"><HomeIcon />Today</Link>
          <a href="#coach"><ChatIcon />Ask Coach</a>
          <a href="#workouts"><DumbbellIcon />Workouts</a>
          <a href="#progress"><ChartIcon />Progress</a>
          <a href="#research"><BookIcon />Research</a>
          <a href="#feedback"><ChatIcon />Feedback</a>
        </nav>
        <div className="sidebar-profile preview-profile">
          <div className="avatar preview-avatar" aria-hidden="true">{profile === undefined ? "…" : profile ? "✓" : "—"}</div>
          <div><strong>{profileLabel}</strong><span>{profileDescription}</span></div>
          <Link className="profile-setup-link" href="/onboarding">{profile === undefined ? "Open" : profile ? "Edit" : "Set up"}</Link>
        </div>
      </aside>

      <section className="dashboard-main">
        <header className="dashboard-header">
          <div>
            <p>No-account scholarship demo</p>
            <h1>{heading}</h1>
            <div className="preview-notice" role="status">
              <strong>Preview dashboard</strong>
              <span>{profileNotice}</span>
              <span>Workout and progress cards remain illustrative</span>
              <Link href="/onboarding">{profileAction}</Link>
            </div>
          </div>
          <nav className="dashboard-legal-links" aria-label="Demo policies">
            <Link href="/privacy">Privacy</Link>
            <Link href="/terms">Terms</Link>
          </nav>
        </header>

        <div className="dashboard-grid">
          <section className="today-panel" id="workouts">
            <div className="panel-heading">
              <div><span className="kicker">Sample workout</span><h2>Upper-body strength example</h2></div>
              <span className="duration"><ClockIcon />45 min</span>
            </div>
            <p className="muted">Example only — this is not a workout assigned to your account.</p>
            <div className="exercise-list">
              <div><span className="exercise-number">01</span><div><strong>Dumbbell bench press</strong><small>3 sets · 8–10 reps</small></div><span>20 kg</span></div>
              <div><span className="exercise-number">02</span><div><strong>One-arm dumbbell row</strong><small>3 sets · 10 reps</small></div><span>18 kg</span></div>
              <div><span className="exercise-number">03</span><div><strong>Seated shoulder press</strong><small>2 sets · 10–12 reps</small></div><span>12 kg</span></div>
            </div>
            <Link className="button button-primary full" href="/onboarding">{profile ? "Edit coaching preferences" : "Set up the AI coach"} <ArrowIcon /></Link>
            <details className="claim-source" id="research">
              <summary><BookIcon />Why this sample?</summary>
              <div><strong>Evidence-linked demonstration</strong><p>This preview shows how exercise order and gradual progression can be explained after a real plan is created.</p><span>Sample dashboard content</span></div>
            </details>
          </section>

          <aside className="readiness-panel">
            <div className="panel-heading">
              <div><span className="kicker">Sample readiness</span><h2>Example recovery state</h2></div>
              <div className="score-circle"><strong>82</strong><span>/100</span></div>
            </div>
            <p className="muted">Illustration only — GymCoachAI has not measured your sleep, energy, or soreness.</p>
            <div className="metric-row metric-positive"><span>Sleep</span><div><i style={{ width: "76%" }} /></div><strong>7.2h</strong></div>
            <div className="metric-row metric-positive"><span>Energy</span><div><i style={{ width: "84%" }} /></div><strong>Good</strong></div>
            <div className="metric-row metric-inverse"><span>Soreness</span><div><i style={{ width: "24%" }} /></div><strong>Low</strong></div>
            <p className="coach-note"><SparkIcon />The public web demo does not record readiness check-ins. Local Streamlit workflows retain that capability for private development.</p>
          </aside>

          <CoachPanel />

          <section className="progress-panel" id="progress">
            <div className="panel-heading">
              <div><span className="kicker">No personal data</span><h2>Progress tracking is not available in the web demo</h2></div>
              <Link className="text-button" href="/privacy">Data policy</Link>
            </div>
            <div className="stat-row">
              <div><span>Workouts</span><strong>{emptyDashboardProgress.workoutsCompleted}<span>/{emptyDashboardProgress.workoutsPlanned}</span></strong></div>
              <div><span>Training time</span><strong>{emptyDashboardProgress.trainingHours}<span>h</span></strong></div>
              <div><span>Volume</span><strong>—</strong></div>
            </div>
            <p className="muted">The no-account web demo does not log workouts or store progress on the public server.</p>
            <div className="bars" aria-label="No weekly workout activity has been logged">
              {activity.map((item, index) => (
                <i key={`${item.day}-${index}`} className="bar-empty">
                  <span className="sr-only">{item.day}: no workout logged</span>
                </i>
              ))}
            </div>
            <div className="bar-labels">
              {activity.map((item, index) => <span key={`${item.day}-label-${index}`}>{item.day}</span>)}
            </div>
            <div className="chart-legend"><span><i className="legend-empty" />No data</span></div>
          </section>

          <FeedbackPanel />
        </div>
      </section>
      <nav className="mobile-nav" aria-label="Mobile dashboard navigation">
        <Link className="active" aria-current="page" href="/dashboard"><HomeIcon /><span>Today</span></Link>
        <a href="#coach"><ChatIcon /><span>Coach</span></a>
        <a href="#workouts"><DumbbellIcon /><span>Train</span></a>
        <a href="#progress"><ChartIcon /><span>Progress</span></a>
        <a href="#feedback"><ChatIcon /><span>Feedback</span></a>
      </nav>
    </main>
  );
}
