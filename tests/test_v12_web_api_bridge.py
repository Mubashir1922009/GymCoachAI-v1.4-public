from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class V12WebApiBridgeTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (WEB / relative).read_text(encoding="utf-8")

    def test_server_only_backend_variable_is_documented(self) -> None:
        example = self.read(".env.example")
        self.assertIn("GYMCOACH_API_URL", example)
        self.assertNotIn("NEXT_PUBLIC_API_BASE_URL", example)

    def test_next_proxy_uses_server_side_backend_url(self) -> None:
        route = self.read("app/api/coach/route.ts")
        backend = self.read("lib/backend.ts")
        self.assertIn('backendUrl("/api/v1/coach")', route)
        self.assertIn("process.env.GYMCOACH_API_URL", backend)
        self.assertNotIn("OPENROUTER_API_KEY", route + backend)
        self.assertNotIn("TAVILY_API_KEY", route + backend)

    def test_browser_calls_same_origin_proxy(self) -> None:
        panel = self.read("components/coach-panel.tsx")
        self.assertIn('fetch("/api/coach"', panel)
        self.assertIn('fetch("/api/health"', panel)
        self.assertNotIn("NEXT_PUBLIC_API_BASE_URL", panel)

    def test_dashboard_uses_live_coach_component(self) -> None:
        dashboard = self.read("app/dashboard/page.tsx")
        self.assertIn('import { CoachPanel }', dashboard)
        self.assertIn("<CoachPanel />", dashboard)
        self.assertNotIn('placeholder="e.g. Replace bench press', dashboard)

    def test_coach_ui_has_loading_error_and_evidence_states(self) -> None:
        panel = self.read("components/coach-panel.tsx")
        for phrase in (
            "Checking safety and evidence",
            "Could not reach the coach",
            "Evidence used",
            "Do not include private medical records",
        ):
            self.assertIn(phrase, panel)

    def test_preview_plan_context_reaches_backend(self) -> None:
        panel = self.read("components/coach-panel.tsx")
        route = self.read("app/api/coach/route.ts")
        preview_data = self.read("lib/preview-data.ts")
        self.assertIn("previewWorkoutPlanSummary", panel)
        self.assertIn("workout_plan_summary: previewWorkoutPlanSummary", panel)
        self.assertIn("record.workout_plan_summary", route)
        self.assertIn("workout_plan_summary: workoutPlanSummary", route)
        self.assertIn("not saved personal workout data", preview_data)

    def test_api_routes_disable_caching(self) -> None:
        coach = self.read("app/api/coach/route.ts")
        health = self.read("app/api/health/route.ts")
        self.assertIn('"Cache-Control": "no-store"', coach)
        self.assertIn('"Cache-Control": "no-store"', health)

    def test_health_proves_server_to_server_proxy_authentication(self) -> None:
        health = self.read("app/api/health/route.ts")
        self.assertIn("backendProxyToken", health)
        self.assertIn('backendUrl("/api/v1/readiness")', health)
        self.assertIn('"X-GymCoach-Proxy-Token"', health)

    def test_proxy_rejects_non_string_coaching_fields(self) -> None:
        route = self.read("app/api/coach/route.ts")
        self.assertIn('typeof record.question === "string"', route)
        self.assertIn('typeof rawWorkoutPlanSummary === "string"', route)
        self.assertIn('typeof rawContent !== "string"', route)
        self.assertNotIn("String(record.question", route)

    def test_proxy_uses_client_ip_only_behind_trusted_vercel_edge(self) -> None:
        route = self.read("app/api/coach/route.ts")
        self.assertIn('process.env.VERCEL !== "1"', route)
        self.assertIn('"shared-demo-client"', route)
        self.assertNotIn('request.headers.get("x-real-ip")', route)


if __name__ == "__main__":
    unittest.main()
