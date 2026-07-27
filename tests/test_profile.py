from core.profile import (
    create_default_profile,
    normalize_profile,
    profile_to_prompt,
)


def main() -> None:
    """
    Test GymCoachAI's structured personal-profile system.
    """

    raw_profile = {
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
            "dumbbells",
        ],
        "limitations": [],
        "notes": "Prefers evidence-based training.",
    }

    normalized_profile = normalize_profile(raw_profile)

    print("\n========== DEFAULT PROFILE ==========\n")
    print(create_default_profile())

    print("\n========== NORMALIZED PROFILE ==========\n")
    print(normalized_profile)

    print("\n========== AI PROFILE CONTEXT ==========\n")
    print(profile_to_prompt(normalized_profile))

    # Confirm important values remain correct.
    assert normalized_profile["name"] == "Test Athlete"
    assert normalized_profile["age"] == 18
    assert normalized_profile["goal"] == "muscle_gain"
    assert normalized_profile["experience_level"] == "intermediate"
    assert normalized_profile["training_days_per_week"] == 5
    assert normalized_profile["session_minutes"] == 75

    # Duplicate equipment should be removed case-insensitively.
    assert normalized_profile["equipment"] == [
        "Barbell",
        "Dumbbells",
        "Bench",
    ]

    print("\nProfile system test passed successfully.\n")


if __name__ == "__main__":
    main()
