"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowIcon, CheckIcon, DumbbellIcon, SparkIcon } from "@/components/icons";
import { Brand } from "@/components/brand";
import { trackAnalyticsEvent } from "@/lib/analytics";
import {
  defaultCoachProfile,
  readCoachProfile,
  removeCoachProfile,
  writeCoachProfile,
  type CoachProfile,
} from "@/lib/coach-profile";

const goalOptions: Array<[CoachProfile["goal"], string, string]> = [
  ["muscle_gain", "Build muscle", "Gain size with progressive training"],
  ["strength", "Get stronger", "Focus on measurable performance"],
  ["general_fitness", "Improve fitness", "Build energy and consistency"],
  ["fat_loss", "Lose fat safely", "Support gradual, sustainable progress"],
  ["endurance", "Build endurance", "Improve work capacity and conditioning"],
];

const coachingStyles: Array<[CoachProfile["communication_style"], string, string]> = [
  ["direct", "Direct", "Clear corrections, minimal sugar-coating"],
  ["balanced", "Balanced", "Honest, practical and encouraging"],
  ["supportive", "Supportive", "Calm guidance when training feels difficult"],
];

const motivationStyles: Array<[CoachProfile["motivation_style"], string, string]> = [
  ["encouraging", "Encouragement", "Build momentum through achievable steps"],
  ["accountability", "Accountability", "Turn advice into a clear commitment"],
  ["analytical", "Evidence", "Use reasoning and measurable progress"],
];

function splitList(value: string): string[] {
  return value.split(",").map((item) => item.trim()).filter(Boolean).slice(0, 30);
}

export default function OnboardingPage() {
  const router = useRouter();
  const [profile, setProfile] = useState<CoachProfile>(defaultCoachProfile);
  const [equipmentText, setEquipmentText] = useState("");
  const [limitationsText, setLimitationsText] = useState("");
  const [saved, setSaved] = useState(false);
  const [saveError, setSaveError] = useState("");

  useEffect(() => {
    let active = true;
    trackAnalyticsEvent("onboarding_started");

    queueMicrotask(() => {
      if (!active) return;
      const stored = readCoachProfile();
      if (!stored) return;
      setProfile(stored);
      setEquipmentText(stored.equipment.join(", "));
      setLimitationsText(stored.limitations.join(", "));
    });

    return () => {
      active = false;
    };
  }, []);

  function update<K extends keyof CoachProfile>(key: K, value: CoachProfile[K]) {
    setProfile((current) => ({ ...current, [key]: value }));
  }

  function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const stored = writeCoachProfile({
      ...profile,
      equipment: splitList(equipmentText),
      limitations: splitList(limitationsText),
    });
    if (!stored) {
      setSaved(false);
      setSaveError(
        "This browser blocked local storage. Your profile was not saved or sent.",
      );
      return;
    }
    setSaveError("");
    setSaved(true);
    trackAnalyticsEvent("onboarding_completed");
    window.setTimeout(() => router.push("/dashboard#coach"), 350);
  }

  function deleteProfile() {
    if (!removeCoachProfile()) {
      setSaveError("This browser could not remove the saved profile.");
      return;
    }
    setProfile(defaultCoachProfile);
    setEquipmentText("");
    setLimitationsText("");
    setSaved(false);
    setSaveError("");
  }

  return (
    <main className="onboarding-shell" id="main-content">
      <header className="onboarding-top">
        <Brand/>
        <nav aria-label="Onboarding links">
          <Link href="/privacy">Privacy</Link>
          <Link href="/terms">Terms</Link>
          <Link href="/dashboard">Exit</Link>
        </nav>
      </header>
      <div className="onboarding-layout">
        <aside className="onboarding-aside">
          <div>
            <span className="step-label">Personal coaching</span>
            <h1>Build a coach that fits you.</h1>
            <p>GymCoachAI adapts to preferences you choose. It does not secretly diagnose your personality.</p>
          </div>
          <div className="steps">
            <div className="done"><span><CheckIcon/></span><p><strong>Training</strong><small>Goal, experience and schedule</small></p></div>
            <div className="done"><span><CheckIcon/></span><p><strong>Environment</strong><small>Equipment and limitations</small></p></div>
            <div className="done"><span><CheckIcon/></span><p><strong>Coach style</strong><small>Tone, detail and motivation</small></p></div>
            <div className="done"><span><CheckIcon/></span><p><strong>Mindset</strong><small>Confidence and consistency barrier</small></p></div>
          </div>
          <div className="privacy-note"><SparkIcon/><p><strong>Saved in this browser.</strong><br/>The profile is sent only with coaching requests.</p></div>
        </aside>

        <form className="onboarding-card profile-builder" onSubmit={saveProfile}>
          <div className="progress-line"><i className="profile-progress"/></div>
          <div className="question-head">
            <span className="icon-box"><DumbbellIcon/></span>
            <span className="kicker">Your coaching profile</span>
            <h2>How should your coach work?</h2>
            <p>Choose what genuinely fits. You can edit this any time.</p>
          </div>

          <section className="profile-section">
            <div className="profile-section-head"><span>01</span><div><strong>Training goal</strong><small>What matters most right now?</small></div></div>
            <div className="goal-options compact-options">
              {goalOptions.map(([value, title, description]) => (
                <button key={value} type="button" aria-pressed={profile.goal === value} className={profile.goal === value ? "selected" : ""} onClick={() => update("goal", value)}>
                  <span className="radio">{profile.goal === value && <i/>}</span>
                  <span><strong>{title}</strong><small>{description}</small></span>
                  {profile.goal === value && <CheckIcon/>}
                </button>
              ))}
            </div>
          </section>

          <section className="profile-section profile-grid-fields">
            <label><span>Experience</span><select value={profile.experience_level} onChange={(event) => update("experience_level", event.target.value as CoachProfile["experience_level"])}><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></label>
            <label><span>Training days each week</span><input type="number" min="1" max="7" value={profile.training_days_per_week} onChange={(event) => update("training_days_per_week", Number(event.target.value))}/></label>
            <label><span>Normal session length</span><select value={profile.session_minutes} onChange={(event) => update("session_minutes", Number(event.target.value))}><option value={30}>30 minutes</option><option value={45}>45 minutes</option><option value={60}>60 minutes</option><option value={75}>75 minutes</option><option value={90}>90 minutes</option></select></label>
            <label><span>Age (optional)</span><input type="number" min="13" max="100" value={profile.age ?? ""} onChange={(event) => update("age", event.target.value ? Number(event.target.value) : null)}/></label>
            <label className="field-wide"><span>Equipment</span><input value={equipmentText} maxLength={800} onChange={(event) => setEquipmentText(event.target.value)} placeholder="Dumbbells, bench, resistance bands"/><small>Separate items with commas.</small></label>
            <label className="field-wide"><span>Limitations or movements to avoid</span><input value={limitationsText} maxLength={800} onChange={(event) => setLimitationsText(event.target.value)} placeholder="Leave blank when none"/></label>
          </section>

          <section className="profile-section">
            <div className="profile-section-head"><span>02</span><div><strong>Communication style</strong><small>How should feedback sound?</small></div></div>
            <div className="preference-grid">
              {coachingStyles.map(([value, title, description]) => (
                <button key={value} type="button" aria-pressed={profile.communication_style === value} className={profile.communication_style === value ? "selected" : ""} onClick={() => update("communication_style", value)}><strong>{title}</strong><small>{description}</small></button>
              ))}
            </div>
          </section>

          <section className="profile-section">
            <div className="profile-section-head"><span>03</span><div><strong>Motivation style</strong><small>What helps you act?</small></div></div>
            <div className="preference-grid">
              {motivationStyles.map(([value, title, description]) => (
                <button key={value} type="button" aria-pressed={profile.motivation_style === value} className={profile.motivation_style === value ? "selected" : ""} onClick={() => update("motivation_style", value)}><strong>{title}</strong><small>{description}</small></button>
              ))}
            </div>
          </section>

          <section className="profile-section profile-grid-fields">
            <label><span>Answer detail</span><select value={profile.detail_level} onChange={(event) => update("detail_level", event.target.value as CoachProfile["detail_level"])}><option value="brief">Brief</option><option value="standard">Normal</option><option value="detailed">Detailed</option></select></label>
            <label><span>Current confidence</span><select value={profile.confidence_level} onChange={(event) => update("confidence_level", event.target.value as CoachProfile["confidence_level"])}><option value="low">Low — keep it simple</option><option value="medium">Medium</option><option value="high">High — challenge me</option></select></label>
            <label className="field-wide"><span>Main consistency barrier</span><input value={profile.consistency_barrier} maxLength={300} onChange={(event) => update("consistency_barrier", event.target.value)} placeholder="e.g. school schedule, low energy, losing motivation"/></label>
            <label className="field-wide"><span>Anything else the coach should know?</span><textarea rows={3} value={profile.notes} maxLength={1000} onChange={(event) => update("notes", event.target.value)} placeholder="Preferences, routine, or context that changes your training"/></label>
          </section>

          <div className="onboarding-actions profile-save-actions">
            <span role={saveError ? "alert" : "status"}>
              {saveError || (saved
                ? "Profile saved — opening your coach…"
                : "Saved only in this browser. You can delete it at any time.")}
            </span>
            <div>
              <button className="button button-secondary" type="button" onClick={deleteProfile}>Delete saved profile</button>
              <button className="button button-primary" type="submit">Continue to your coach <ArrowIcon/></button>
            </div>
          </div>
        </form>
      </div>
    </main>
  );
}
