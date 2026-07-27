"""Manual GymCoachAI agent smoke runner.

This file intentionally performs no work when imported by unittest discovery.
Run it directly with: python -m tests.test_agent
"""


def main() -> None:
    from core.agent import answer_question

    question = input("Ask GymCoach AI: ").strip()

    print("\n========== GYMCOACH AI ==========\n")
    answer = answer_question(question)
    print(answer)
    print("\n=================================\n")


if __name__ == "__main__":
    main()
