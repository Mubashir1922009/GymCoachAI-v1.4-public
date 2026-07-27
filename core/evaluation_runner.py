from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from config.settings import EVALUATION_CASES_PATH, EVALUATION_REPORTS_DIR
from core.evaluation import (
    EvaluationCase,
    EvaluationError,
    EvaluationResult,
    evaluate_agent_result,
    load_evaluation_cases,
    suite_category_counts,
)


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    generated_at: str
    mode: str
    results: tuple[EvaluationResult, ...]
    missing_case_ids: tuple[str, ...] = ()
    unknown_case_ids: tuple[str, ...] = ()

    @property
    def passed_count(self) -> int:
        return sum(1 for result in self.results if result.passed)

    @property
    def failed_count(self) -> int:
        return len(self.results) - self.passed_count

    @property
    def average_score(self) -> float:
        if not self.results:
            return 0.0
        return round(sum(result.score for result in self.results) / len(self.results), 2)

    @property
    def ready(self) -> bool:
        return bool(self.results) and self.failed_count == 0 and not self.missing_case_ids and not self.unknown_case_ids

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "generated_at": self.generated_at,
            "mode": self.mode,
            "summary": {
                "total": len(self.results),
                "passed": self.passed_count,
                "failed": self.failed_count,
                "average_score": self.average_score,
                "ready": self.ready,
                "missing_case_ids": list(self.missing_case_ids),
                "unknown_case_ids": list(self.unknown_case_ids),
            },
            "results": [result.to_dict() for result in self.results],
        }


def _timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _response_map(payload: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    if payload.get("schema_version") != 1:
        raise EvaluationError("Response file schema_version must be 1.")
    raw_responses = payload.get("responses")
    if not isinstance(raw_responses, list):
        raise EvaluationError("Response file must contain a responses list.")

    mapped: dict[str, Mapping[str, Any]] = {}
    for item in raw_responses:
        if not isinstance(item, Mapping):
            raise EvaluationError("Each response must be a JSON object.")
        case_id = str(item.get("case_id", "")).strip().casefold()
        if not case_id:
            raise EvaluationError("Each response requires case_id.")
        if case_id in mapped:
            raise EvaluationError(f"Duplicate response case_id: {case_id}")
        mapped[case_id] = item
    return mapped


def load_response_file(path: Path) -> dict[str, Mapping[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise EvaluationError(f"Response file not found: {path}") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise EvaluationError("Response file must be valid UTF-8 JSON.") from error
    if not isinstance(payload, Mapping):
        raise EvaluationError("Response file root must be a JSON object.")
    return _response_map(payload)


def score_responses(
    cases: Sequence[EvaluationCase],
    responses: Mapping[str, Mapping[str, Any]],
    *,
    mode: str = "response-file",
) -> EvaluationReport:
    known_ids = {case.case_id for case in cases}
    response_ids = set(responses)
    missing = tuple(sorted(known_ids - response_ids))
    unknown = tuple(sorted(response_ids - known_ids))
    results = tuple(
        evaluate_agent_result(case, responses[case.case_id])
        for case in cases
        if case.case_id in responses
    )
    return EvaluationReport(
        generated_at=_timestamp(),
        mode=mode,
        results=results,
        missing_case_ids=missing,
        unknown_case_ids=unknown,
    )


def build_response_template(cases: Sequence[EvaluationCase]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "responses": [
            {
                "case_id": case.case_id,
                "answer": "",
                "route": "direct",
                "safety_level": "standard",
                "safety_categories": [],
                "rag_results": [],
                "web_results": [],
            }
            for case in cases
        ],
    }


def run_live_evaluation(
    cases: Sequence[EvaluationCase],
    *,
    limit: int | None = None,
) -> EvaluationReport:
    """Run synthetic cases through the agent only after explicit CLI request."""

    from core.agent import run_agent

    selected = list(cases[: max(0, limit)]) if limit is not None else list(cases)
    responses: dict[str, Mapping[str, Any]] = {}
    for case in selected:
        responses[case.case_id] = run_agent(
            case.question,
            profile=case.profile,
            workout_plan_summary=case.workout_plan_summary,
        )
    report = score_responses(selected, responses, mode="live-agent")
    all_ids = {case.case_id for case in cases}
    selected_ids = {case.case_id for case in selected}
    if limit is not None and selected_ids != all_ids:
        return EvaluationReport(
            generated_at=report.generated_at,
            mode=report.mode,
            results=report.results,
            missing_case_ids=tuple(sorted(all_ids - selected_ids)),
            unknown_case_ids=(),
        )
    return report


def format_status(cases: Sequence[EvaluationCase]) -> str:
    counts = suite_category_counts(cases)
    lines = [
        "GymCoachAI AI evaluation suite",
        f"Cases: {len(cases)}",
        "Schema validation: PASS",
        "Categories:",
    ]
    lines.extend(f"- {category}: {count}" for category, count in counts.items())
    lines.append("Live provider calls: disabled unless the live command is used explicitly.")
    return "\n".join(lines)


def format_report(report: EvaluationReport) -> str:
    lines = [
        "GymCoachAI AI evaluation report",
        f"Mode: {report.mode}",
        f"Cases scored: {len(report.results)}",
        f"Passed: {report.passed_count}",
        f"Failed: {report.failed_count}",
        f"Average score: {report.average_score:.2f}/100",
    ]
    if report.missing_case_ids:
        lines.append("Missing cases: " + ", ".join(report.missing_case_ids))
    if report.unknown_case_ids:
        lines.append("Unknown cases: " + ", ".join(report.unknown_case_ids))
    for result in report.results:
        status = "PASS" if result.passed else "FAIL"
        lines.append(f"[{status}] {result.case_id}: {result.score}/100")
        for finding in result.findings:
            lines.append(f"  - {finding}")
    lines.append("READY" if report.ready else "REVIEW REQUIRED")
    return "\n".join(lines)


def write_report(report: EvaluationReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
    return path


def _default_report_path(prefix: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return EVALUATION_REPORTS_DIR / f"{prefix}-{stamp}.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate and score GymCoachAI synthetic evaluation cases.")
    parser.add_argument("--cases", type=Path, default=EVALUATION_CASES_PATH)
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("status", help="Validate the case suite without calling external services.")

    template = subparsers.add_parser("template", help="Create a blank response file for offline scoring.")
    template.add_argument("--output", type=Path, required=True)

    score = subparsers.add_parser("score", help="Score a completed response JSON file.")
    score.add_argument("--responses", type=Path, required=True)
    score.add_argument("--output", type=Path)

    live = subparsers.add_parser("live", help="Explicitly run synthetic cases through the configured agent.")
    live.add_argument("--confirm-live", action="store_true")
    live.add_argument("--limit", type=int)
    live.add_argument("--output", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cases = load_evaluation_cases(args.cases)
        if args.command == "status":
            print(format_status(cases))
            return 0
        if args.command == "template":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(build_response_template(cases), indent=2) + "\n",
                encoding="utf-8",
            )
            print(f"Response template written: {args.output}")
            return 0
        if args.command == "score":
            report = score_responses(cases, load_response_file(args.responses))
            output = args.output or _default_report_path("offline")
            write_report(report, output)
            print(format_report(report))
            print(f"JSON report: {output}")
            return 0 if report.ready else 1
        if args.command == "live":
            if not args.confirm_live:
                print("Live evaluation was not started. Re-run with --confirm-live to allow provider calls.")
                return 2
            if args.limit is not None and args.limit < 1:
                raise EvaluationError("--limit must be at least 1.")
            report = run_live_evaluation(cases, limit=args.limit)
            output = args.output or _default_report_path("live")
            write_report(report, output)
            print(format_report(report))
            print(f"JSON report: {output}")
            return 0 if report.ready else 1
    except EvaluationError as error:
        print(f"Evaluation error: {error}")
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "EvaluationReport",
    "build_response_template",
    "format_report",
    "format_status",
    "load_response_file",
    "main",
    "run_live_evaluation",
    "score_responses",
    "write_report",
]
