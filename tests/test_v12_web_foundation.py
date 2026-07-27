from pathlib import Path
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class V12WebFoundationTests(unittest.TestCase):
    def test_package_is_private_next_app(self):
        package = json.loads((WEB / "package.json").read_text(encoding="utf-8"))
        self.assertTrue(package["private"])
        self.assertIn("next", package["dependencies"])
        self.assertIn("build", package["scripts"])

    def test_app_router_entrypoints_exist(self):
        for path in ["app/layout.tsx", "app/page.tsx", "app/dashboard/page.tsx", "app/onboarding/page.tsx"]:
            self.assertTrue((WEB / path).is_file(), path)

    def test_routes_have_primary_actions(self):
        landing = (WEB / "app/page.tsx").read_text(encoding="utf-8")
        dashboard = (WEB / "app/dashboard/page.tsx").read_text(encoding="utf-8")
        coach_panel = (WEB / "components/coach-panel.tsx").read_text(encoding="utf-8")
        self.assertIn("Set up my AI coach", landing)
        self.assertIn("Set up your coach", dashboard)
        self.assertIn("Ask GymCoachAI", coach_panel)

    def test_onboarding_is_keyboard_semantic(self):
        onboarding = (WEB / "app/onboarding/page.tsx").read_text(encoding="utf-8")
        self.assertIn("<button", onboarding)
        self.assertIn("Continue", onboarding)

    def test_responsive_mobile_navigation_exists(self):
        dashboard = (WEB / "app/dashboard/page.tsx").read_text(encoding="utf-8")
        css = (WEB / "app/globals.css").read_text(encoding="utf-8")
        self.assertIn("mobile-nav", dashboard)
        self.assertIn("@media(max-width:900px)", css)

    def test_mobile_viewport_uses_device_width(self):
        layout = (WEB / "app/layout.tsx").read_text(encoding="utf-8")
        self.assertIn("Viewport", layout)
        self.assertIn('width: "device-width"', layout)
        self.assertIn("initialScale: 1", layout)

    def test_design_docs_exist(self):
        self.assertTrue((ROOT / "docs/V1_4_PRODUCT_DESIGN.md").is_file())
        self.assertTrue((ROOT / "docs/V1_4_ARCHITECTURE.md").is_file())

    def test_frontend_env_example_has_no_secret(self):
        env = (WEB / ".env.example").read_text(encoding="utf-8")
        self.assertIn("GYMCOACH_API_URL", env)
        self.assertNotIn("NEXT_PUBLIC_API_BASE_URL", env)
        self.assertNotIn("API_KEY", env)


if __name__ == "__main__":
    unittest.main()
