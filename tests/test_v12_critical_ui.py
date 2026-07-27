from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class V12CriticalUiTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (WEB / relative).read_text(encoding="utf-8")

    def test_marketing_copy_has_no_account_greeting_or_dev_tag(self):
        page = self.read("app/page.tsx")
        self.assertNotIn("Good morning, Alex", page)
        self.assertNotIn("v1.2 preview", page)
        self.assertIn("Sample plan", page)

    def test_public_cta_is_specific(self):
        landing = self.read("app/page.tsx")
        self.assertIn("Set up my AI coach", landing)
        self.assertIn('href="/onboarding"', landing)

    def test_dashboard_does_not_fake_a_user_identity(self):
        dashboard = self.read("app/dashboard/page.tsx")
        data = self.read("lib/preview-data.ts")
        self.assertIn("Preview dashboard", dashboard)
        self.assertIn("No profile connected", data)
        self.assertNotIn("dashboardUser.displayName", dashboard)
        self.assertNotIn("Alex", dashboard + data)

    def test_marketing_sample_metrics_are_not_shown_as_personal_progress(self):
        landing = self.read("app/page.tsx")
        dashboard = self.read("app/dashboard/page.tsx")
        self.assertIn("weeklyProgress", landing)
        self.assertIn("emptyDashboardProgress", dashboard)
        self.assertNotIn("weeklyProgress", dashboard)
        self.assertIn(
            "The no-account web demo does not log workouts or store progress",
            dashboard,
        )
        self.assertNotIn("Weekly streak", landing)
        self.assertNotIn("Sessions</span><strong>18", landing)

    def test_no_data_bars_are_explicit(self):
        dashboard = self.read("app/dashboard/page.tsx")
        css = self.read("app/critical-fixes.css")
        self.assertIn('state: "empty"', dashboard)
        self.assertIn("No data", dashboard)
        self.assertIn(".bar-empty", css)
        self.assertIn("dashed", css)

    def test_custom_evidence_brand_mark_replaces_sparkle(self):
        brand = self.read("components/brand.tsx")
        self.assertIn("CitationBarbellMark", brand)
        self.assertNotIn("SparkIcon", brand)

    def test_claim_source_is_inline_and_expandable(self):
        dashboard = self.read("app/dashboard/page.tsx")
        self.assertIn("<details", dashboard)
        self.assertIn("Why this sample?", dashboard)
        self.assertIn("Sample dashboard content", dashboard)

    def test_footer_has_public_policy_links(self):
        landing = self.read("app/page.tsx")
        self.assertIn('href="/privacy"', landing)
        self.assertIn('href="/terms"', landing)
        self.assertTrue((WEB / "app/privacy/page.tsx").is_file())
        self.assertTrue((WEB / "app/terms/page.tsx").is_file())

    def test_375px_rules_exist(self):
        css = self.read("app/critical-fixes.css")
        self.assertIn("@media(max-width:600px)", css)
        self.assertIn("calc(100vw - 46px)", css)


if __name__ == "__main__":
    unittest.main()
