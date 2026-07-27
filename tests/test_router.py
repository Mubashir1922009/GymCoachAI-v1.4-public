"""Manual routing smoke runner.

This file intentionally performs no work when imported by unittest discovery.
Run it directly with: python -m tests.test_router
"""


def main() -> None:
    from core.router import decide_route

    questions = [
        "Hello, how are you?",
        "What does my uploaded research say about exercise self-efficacy?",
        "What is the latest research on creatine?",
        "Compare my uploaded research with current internet evidence.",
    ]

    for question in questions:
        route = decide_route(question)
        print()
        print("Question:", question)
        print("Route:", route)


if __name__ == "__main__":
    main()
