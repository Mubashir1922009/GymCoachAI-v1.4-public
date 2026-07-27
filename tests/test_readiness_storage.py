"""SQLite tests for v0.9 readiness check-ins."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from core.readiness import create_readiness_check_in
from storage.database import (
    DATABASE_SCHEMA_VERSION,
    database_connection,
    initialize_database,
)
from storage.readiness_check_ins import (
    list_readiness_check_ins,
    load_latest_readiness_check_in,
    load_readiness_check_in,
    readiness_check_in_exists,
    save_readiness_check_in,
)


class ReadinessStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        self.database_path = Path(self.temp.name) / "readiness.db"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _check_in(
        self,
        *,
        user_id: str = "test-user",
        checked_at: str = "2026-07-25T06:00:00+00:00",
        check_in_id: str = "11111111-2222-3333-4444-555555555555",
    ):
        return create_readiness_check_in(
            user_id=user_id,
            sleep_quality=4,
            energy_level=4,
            soreness_level=1,
            stress_level=2,
            available_minutes=60,
            planned_session_minutes=60,
            notes="Ready",
            checked_at=checked_at,
            check_in_id=check_in_id,
        )

    def test_schema_version_and_table(self) -> None:
        initialize_database(self.database_path)
        with database_connection(self.database_path) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            indexes = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index'"
                ).fetchall()
            }
        self.assertEqual(version, DATABASE_SCHEMA_VERSION)
        self.assertEqual(DATABASE_SCHEMA_VERSION, 5)
        self.assertIn("readiness_check_ins", tables)
        self.assertIn("idx_readiness_check_ins_user_checked", indexes)

    def test_save_and_reload_complete_snapshot(self) -> None:
        check_in = self._check_in()
        saved = save_readiness_check_in(
            check_in["user_id"], check_in, database_path=self.database_path
        )
        loaded = load_readiness_check_in(
            check_in["user_id"],
            check_in["check_in_id"],
            database_path=self.database_path,
        )
        self.assertEqual(saved, check_in)
        self.assertEqual(loaded, check_in)

    def test_duplicate_id_is_rejected(self) -> None:
        check_in = self._check_in()
        save_readiness_check_in(
            check_in["user_id"], check_in, database_path=self.database_path
        )
        with self.assertRaisesRegex(ValueError, "already exists"):
            save_readiness_check_in(
                check_in["user_id"], check_in, database_path=self.database_path
            )

    def test_user_mismatch_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "does not belong"):
            save_readiness_check_in(
                "other-user",
                self._check_in(user_id="owner"),
                database_path=self.database_path,
            )

    def test_user_isolation(self) -> None:
        check_in = self._check_in(user_id="owner")
        save_readiness_check_in(
            "owner", check_in, database_path=self.database_path
        )
        self.assertIsNone(
            load_readiness_check_in(
                "other",
                check_in["check_in_id"],
                database_path=self.database_path,
            )
        )
        self.assertFalse(
            readiness_check_in_exists(
                "other",
                check_in["check_in_id"],
                database_path=self.database_path,
            )
        )

    def test_latest_check_in_is_newest(self) -> None:
        older = self._check_in(
            checked_at="2026-07-24T06:00:00+00:00",
            check_in_id="11111111-2222-3333-4444-555555555555",
        )
        newer = self._check_in(
            checked_at="2026-07-25T06:00:00+00:00",
            check_in_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        )
        save_readiness_check_in(
            "test-user", older, database_path=self.database_path
        )
        save_readiness_check_in(
            "test-user", newer, database_path=self.database_path
        )
        latest = load_latest_readiness_check_in(
            "test-user", database_path=self.database_path
        )
        self.assertIsNotNone(latest)
        self.assertEqual(latest["check_in_id"], newer["check_in_id"])

    def test_list_is_newest_first_and_respects_limit(self) -> None:
        entries = [
            self._check_in(
                checked_at=f"2026-07-{day:02d}T06:00:00+00:00",
                check_in_id=check_in_id,
            )
            for day, check_in_id in (
                (23, "11111111-2222-3333-4444-555555555555"),
                (24, "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
                (25, "99999999-8888-7777-6666-555555555555"),
            )
        ]
        for entry in entries:
            save_readiness_check_in(
                "test-user", entry, database_path=self.database_path
            )
        listed = list_readiness_check_ins(
            "test-user", limit=2, database_path=self.database_path
        )
        self.assertEqual(len(listed), 2)
        self.assertEqual(listed[0]["checked_at"], entries[2]["checked_at"])
        self.assertEqual(listed[1]["checked_at"], entries[1]["checked_at"])

    def test_invalid_limit_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "limit"):
            list_readiness_check_ins(
                "test-user", limit=0, database_path=self.database_path
            )

    def test_empty_user_returns_empty_results(self) -> None:
        self.assertIsNone(
            load_latest_readiness_check_in(
                "", database_path=self.database_path
            )
        )
        self.assertEqual(
            list_readiness_check_ins("", database_path=self.database_path),
            [],
        )

    def test_corrupt_recommendation_is_rejected_on_load(self) -> None:
        check_in = self._check_in()
        save_readiness_check_in(
            "test-user", check_in, database_path=self.database_path
        )
        with database_connection(self.database_path) as connection:
            connection.execute(
                """
                UPDATE readiness_check_ins
                SET recommendation_json = ?
                WHERE check_in_id = ?
                """,
                (json.dumps({"invalid": True}), check_in["check_in_id"]),
            )
        with self.assertRaisesRegex(ValueError, "Stored readiness data"):
            load_readiness_check_in(
                "test-user",
                check_in["check_in_id"],
                database_path=self.database_path,
            )


if __name__ == "__main__":
    unittest.main()
