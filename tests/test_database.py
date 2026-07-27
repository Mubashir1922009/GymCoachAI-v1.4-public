from pathlib import Path
from tempfile import TemporaryDirectory

from storage.database import (
    delete_profile,
    initialize_database,
    load_profile,
    profile_exists,
    save_profile,
)


def main() -> None:
    """
    Test the permanent profile database using a temporary file.
    """

    with TemporaryDirectory() as temporary_directory:
        database_path = (
            Path(temporary_directory)
            / "test_gymcoach.db"
        )

        user_id = "test-user-001"

        original_profile = {
            "name": "Test Athlete",
            "age": 18,
            "goal": "muscle_gain",
            "experience_level": "intermediate",
            "training_days_per_week": 5,
            "session_minutes": 75,
            "equipment": [
                "Barbell",
                "Dumbbells",
                "Bench",
            ],
            "limitations": [],
            "notes": (
                "Prefers evidence-based training."
            ),
        }

        print(
            "\n========== INITIALIZE ==========\n"
        )

        initialize_database(
            database_path
        )

        assert database_path.exists()

        print(
            f"Database created at: "
            f"{database_path}"
        )

        print(
            "\n========== SAVE ==========\n"
        )

        saved_profile = save_profile(
            user_id=user_id,
            profile=original_profile,
            database_path=database_path,
        )

        print(saved_profile)

        assert profile_exists(
            user_id=user_id,
            database_path=database_path,
        )

        print(
            "\n========== LOAD ==========\n"
        )

        loaded_profile = load_profile(
            user_id=user_id,
            database_path=database_path,
        )

        print(loaded_profile)

        assert loaded_profile is not None
        assert (
            loaded_profile["name"]
            == "Test Athlete"
        )
        assert (
            loaded_profile["goal"]
            == "muscle_gain"
        )
        assert (
            loaded_profile[
                "training_days_per_week"
            ]
            == 5
        )
        assert loaded_profile["equipment"] == [
            "Barbell",
            "Dumbbells",
            "Bench",
        ]

        print(
            "\n========== UPDATE ==========\n"
        )

        updated_profile = dict(
            original_profile
        )

        updated_profile[
            "training_days_per_week"
        ] = 4

        updated_profile[
            "session_minutes"
        ] = 60

        save_profile(
            user_id=user_id,
            profile=updated_profile,
            database_path=database_path,
        )

        loaded_updated_profile = load_profile(
            user_id=user_id,
            database_path=database_path,
        )

        print(loaded_updated_profile)

        assert loaded_updated_profile is not None

        assert (
            loaded_updated_profile[
                "training_days_per_week"
            ]
            == 4
        )

        assert (
            loaded_updated_profile[
                "session_minutes"
            ]
            == 60
        )

        print(
            "\n========== DELETE ==========\n"
        )

        deleted = delete_profile(
            user_id=user_id,
            database_path=database_path,
        )

        assert deleted is True

        assert not profile_exists(
            user_id=user_id,
            database_path=database_path,
        )

        assert load_profile(
            user_id=user_id,
            database_path=database_path,
        ) is None

        print(
            "Profile deleted successfully."
        )

    print(
        "\nPermanent profile database "
        "test passed successfully.\n"
    )


if __name__ == "__main__":
    main()
