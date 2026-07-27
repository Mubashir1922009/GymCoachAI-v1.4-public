import Link from "next/link";

function CitationBarbellMark() {
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true" focusable="false">
      <path d="M8 12H5v16h3M32 12h3v16h-3" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M11 17v6m4-8v10m10-10v10m4-8v6M15 20h10" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
      <path d="m17.2 20.4 2.1 2.1 4.1-4.6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link className="brand" href="/" aria-label="GymCoachAI home">
      <span className="brand-mark"><CitationBarbellMark /></span>
      {!compact && <span>GymCoach<span>AI</span></span>}
    </Link>
  );
}
