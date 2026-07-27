from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
SOURCE_ROOTS = (WEB / "app", WEB / "components", WEB / "lib")


class V12IdentityPreviewTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (WEB / relative).read_text(encoding="utf-8")

    def source_files(self):
        for root in SOURCE_ROOTS:
            for pattern in ("*.tsx", "*.ts"):
                yield from root.rglob(pattern)

    def test_no_fake_person_is_hardcoded(self):
        combined = "\n".join(
            path.read_text(encoding="utf-8")
            for path in self.source_files()
        )
        self.assertNotIn("Alex", combined)
        self.assertNotIn("Rivera", combined)

    def test_dashboard_is_clearly_marked_as_preview(self):
        dashboard = self.read("app/dashboard/page.tsx")
        self.assertIn("Preview dashboard", dashboard)
        self.assertIn("No personal profile loaded", dashboard)
        self.assertIn('href="/onboarding"', dashboard)
        self.assertIn("Ready to explore?", dashboard)

    def test_preview_data_contains_no_user_identity(self):
        data = self.read("lib/preview-data.ts")
        self.assertIn("No profile connected", data)
        self.assertNotIn("displayName", data)
        self.assertNotIn("initialsFor", data)

    def test_preview_dashboard_does_not_claim_personal_progress(self):
        dashboard = self.read("app/dashboard/page.tsx")
        data = self.read("lib/preview-data.ts")
        self.assertIn("emptyDashboardProgress", dashboard)
        self.assertIn(
            "Progress tracking is not available in the web demo",
            dashboard,
        )
        self.assertIn(
            "The no-account web demo does not log workouts or store progress",
            dashboard,
        )
        self.assertIn("workoutsCompleted: 0", data)
        self.assertIn("trainingHours: 0", data)
        self.assertNotIn("volumeChangePercent", dashboard)

    def test_dashboard_uses_preview_mode_not_fake_identity(self):
        dashboard = self.read("app/dashboard/page.tsx")
        self.assertIn('"Preview mode"', dashboard)
        self.assertIn('"No profile connected"', dashboard)
        self.assertIn("profileLabel", dashboard)
        self.assertIn("profileDescription", dashboard)
        self.assertIn("Checking for a profile saved in this browser", dashboard)
        self.assertIn("Loading your demo", dashboard)
        self.assertNotIn("dashboardUser", dashboard)
        self.assertNotIn("Good morning", dashboard)


if __name__ == "__main__":
    unittest.main()
