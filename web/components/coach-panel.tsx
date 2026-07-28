"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { ArrowIcon, BookIcon, SparkIcon } from "@/components/icons";
import type {
  CoachResponse,
  CoachSource,
  ConversationTurn,
  HealthResponse,
} from "@/lib/coach-contracts";
import type { CoachProfile } from "@/lib/coach-profile";
import { readCoachProfile } from "@/lib/coach-profile";
import { previewWorkoutPlanSummary } from "@/lib/preview-data";
import { trackAnalyticsEvent } from "@/lib/analytics";

const quickPrompts = [
  "Make the sample workout shorter without losing the main goal.",
  "Explain why the sample exercises are in this order.",
  "What does the trusted research say about training when sleep was poor?",
];

function sourceMeta(source: CoachSource): string {
  const parts = [source.publisher, source.publication_year ? String(source.publication_year) : ""];
  if (source.page_number) parts.push(`Page ${source.page_number}`);
  return parts.filter(Boolean).join(" · ");
}

function safeExternalUrl(value: string): string {
  try {
    const parsed = new URL(value);
    return parsed.protocol === "https:" && !parsed.username && !parsed.password
      ? parsed.toString()
      : "";
  } catch {
    return "";
  }
}

function renderInlineCoachText(value: string): ReactNode {
  return value.split(/(\*\*[^*]+\*\*)/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={`${index}-${part}`}>{part.slice(2, -2)}</strong>;
    }
    return part;
  });
}

function FormattedCoachAnswer({ answer }: { answer: string }) {
  const lines = answer.split(/\r?\n/);

  return (
    <div className="coach-answer-text">
      {lines.map((rawLine, index) => {
        const line = rawLine.trim();
        if (!line) {
          return <span className="coach-answer-break" aria-hidden="true" key={`break-${index}`} />;
        }

        const numbered = line.match(/^(\d+)[.)]\s+(.*)$/);
        if (numbered) {
          return (
            <div className="coach-answer-step" key={`step-${index}`}>
              <span aria-hidden="true">{numbered[1]}</span>
              <p>{renderInlineCoachText(numbered[2])}</p>
            </div>
          );
        }

        const bullet = line.match(/^[-•]\s+(.*)$/);
        if (bullet) {
          return (
            <div className="coach-answer-bullet" key={`bullet-${index}`}>
              <span aria-hidden="true">•</span>
              <p>{renderInlineCoachText(bullet[1])}</p>
            </div>
          );
        }

        const heading = line.match(/^#{1,3}\s+(.*)$/);
        if (heading) {
          return <h3 key={`heading-${index}`}>{renderInlineCoachText(heading[1])}</h3>;
        }

        return <p key={`paragraph-${index}`}>{renderInlineCoachText(line)}</p>;
      })}
    </div>
  );
}

function EvidenceList({ sources }: { sources: CoachSource[] }) {
  if (!sources.length) return null;
  return (
    <div className="coach-sources" aria-label="Evidence used in this answer">
      <div className="coach-sources-heading">
        <BookIcon />
        <div>
          <strong>Evidence used</strong>
          <span>{sources.length} source{sources.length === 1 ? "" : "s"} linked to the answer</span>
        </div>
      </div>
      <div className="coach-source-list">
        {sources.map((source) => {
          const safeUrl = safeExternalUrl(source.url);
          return (
          <details
            key={`${source.label}-${source.title}-${source.page_number ?? "web"}`}
            onToggle={(event) => {
              if (event.currentTarget.open) trackAnalyticsEvent("evidence_panel_opened");
            }}
          >
            <summary>
              <span className={`source-label source-${source.kind}`}>{source.label}</span>
              <strong>{source.title}</strong>
            </summary>
            <div>
              <p>{sourceMeta(source) || (source.kind === "web" ? "Current web source" : "Trusted research source")}</p>
              {source.evidence_type ? <span>{source.evidence_type.replaceAll("_", " ")}</span> : null}
              {safeUrl ? (
                <a href={safeUrl} target="_blank" rel="noopener noreferrer">Open source</a>
              ) : null}
            </div>
          </details>
          );
        })}
      </div>
    </div>
  );
}

function preferenceLabel(profile: CoachProfile | null): string {
  if (!profile) return "General coaching mode";
  const tone = profile.communication_style === "balanced" ? "balanced" : profile.communication_style;
  const detail = profile.detail_level === "standard" ? "normal detail" : `${profile.detail_level} detail`;
  return `${tone} · ${detail} · ${profile.motivation_style}`;
}

export function CoachPanel() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<CoachResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthReachable, setHealthReachable] = useState<boolean | null>(null);
  const [profile, setProfile] = useState<CoachProfile | null>(null);
  const [conversation, setConversation] = useState<ConversationTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    queueMicrotask(() => {
      if (active) {
        setProfile(readCoachProfile());
      }
    });

    fetch("/api/health", { cache: "no-store" })
      .then(async (response) => {
        const body = (await response.json()) as HealthResponse;
        if (!active) return;
        setHealth(body);
        setHealthReachable(response.ok);
      })
      .catch(() => {
        if (active) setHealthReachable(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const connectionText = useMemo(() => {
    if (healthReachable === null) return "Checking coach connection";
    if (!healthReachable) return "Coach API offline";
    if (!health?.ai_provider_configured) return "API online · AI key needed";
    if (!health.trusted_index_present) return "AI online · research index not found";
    return "AI and trusted research connected";
  }, [health, healthReachable]);
  const connectionClass = healthReachable === null
    ? "checking"
    : healthReachable && health?.ai_provider_configured
      ? health.trusted_index_present ? "online" : "degraded"
      : "offline";

  async function askCoach(nextQuestion?: string) {
    const cleaned = String(nextQuestion ?? question).trim();
    if (!cleaned) {
      setError("Type a question for GymCoachAI first.");
      return;
    }
    setQuestion(cleaned);
    trackAnalyticsEvent("coach_question_submitted");
    setLoading(true);
    setError("");
    setResult(null);
    const recentMessages = conversation.slice(-6);
    try {
      const response = await fetch("/api/coach", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: cleaned,
          ...(profile ? { profile } : {}),
          workout_plan_summary: previewWorkoutPlanSummary,
          recent_messages: recentMessages,
        }),
      });
      const body = await response.json();
      if (!response.ok) {
        throw new Error(typeof body?.detail === "string" ? body.detail : "The coach could not answer right now.");
      }
      const coachResult = body as CoachResponse;
      setResult(coachResult);
      trackAnalyticsEvent("coach_answer_succeeded");
      setConversation((current) => [
        ...current,
        { role: "user", content: cleaned },
        { role: "assistant", content: coachResult.answer },
      ].slice(-8) as ConversationTurn[]);
    } catch (requestError) {
      trackAnalyticsEvent("coach_answer_failed");
      setError(requestError instanceof Error ? requestError.message : "The coach could not answer right now.");
    } finally {
      setLoading(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void askCoach();
  }

  function clearConversation() {
    setConversation([]);
    setResult(null);
    setQuestion("");
    setError("");
  }

  return (
    <section className="coach-panel live-coach-panel" id="coach">
      <div className="coach-orb"><SparkIcon /></div>
      <div className="coach-intro">
        <div className="coach-title-row">
          <span className="kicker">Ask GymCoachAI</span>
          <span className={`connection-state connection-${connectionClass}`}>
            <i aria-hidden="true" />{connectionText}
          </span>
        </div>
        <h2>Talk to a coach, not a template.</h2>
        <p>GymCoachAI keeps the conversation natural while grounding research claims in visible evidence.</p>
        <p className="coach-education-notice">Educational AI demo only — not medical care, emergency support, or a licensed coach.</p>
        <div className={`personalisation-state ${profile ? "personalisation-ready" : "personalisation-general"}`}>
          <strong>{profile ? "Personalised coaching active" : "General coaching mode"}</strong>
          <span>{preferenceLabel(profile)}</span>
          <Link href="/onboarding">{profile ? "Edit preferences" : "Set up your coach"}</Link>
        </div>
      </div>

      <form className="prompt-box live-prompt-box" onSubmit={submit}>
        <label className="sr-only" htmlFor="coach-question">Ask GymCoachAI</label>
        <textarea
          id="coach-question"
          value={question}
          onChange={(event) => setQuestion(event.target.value.slice(0, 2_000))}
          placeholder="e.g. I only have 35 minutes today — what should I change?"
          rows={2}
          disabled={loading}
        />
        <button aria-label="Send question" disabled={loading || !question.trim()}>
          {loading ? <span className="button-loader" aria-hidden="true" /> : <ArrowIcon />}
        </button>
      </form>
      <div className="prompt-support-row">
        <span>{question.length}/2,000</span>
        <span>{conversation.length ? "Conversation context is active only in this browser tab." : "Do not include private medical records or contact details."}</span>
        {conversation.length ? <button type="button" onClick={clearConversation}>Clear conversation</button> : null}
      </div>

      <div className="quick-prompts" aria-label="Example questions">
        {quickPrompts.map((prompt) => (
          <button key={prompt} type="button" disabled={loading} onClick={() => void askCoach(prompt)}>{prompt}</button>
        ))}
      </div>

      <div className="coach-response" aria-live="polite" aria-busy={loading}>
        {loading ? (
          <div className="coach-loading">
            <span className="research-loader" aria-hidden="true"><i /><i /><i /></span>
            <div><strong>Checking safety and evidence for your situation</strong><p>Applying your coaching preferences and reviewing relevant context.</p></div>
          </div>
        ) : null}
        {error ? <div className="coach-error" role="alert"><strong>Could not reach the coach</strong><p>{error}</p></div> : null}
        {result ? (
          <div className="coach-answer">
            <div className="coach-answer-head">
              <span>GymCoachAI</span>
              {result.safety_level !== "standard" ? (
                <div><span>{result.safety_level}</span></div>
              ) : null}
            </div>
            <FormattedCoachAnswer answer={result.answer} />
            {result.error ? <p className="coach-safe-error">The request used a safe fallback: {result.error}</p> : null}
            <EvidenceList sources={result.sources} />
          </div>
        ) : null}
      </div>
    </section>
  );
}
