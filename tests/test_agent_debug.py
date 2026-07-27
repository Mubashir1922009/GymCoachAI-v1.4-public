"""Manual GymCoachAI graph-debug runner.

This file intentionally performs no work when imported by unittest discovery.
Run it directly with: python -m tests.test_agent_debug
"""


def main() -> None:
    """Run GymCoachAI and display its internal workflow results."""
    from core.graph import gym_coach_graph

    question = input("Ask GymCoach AI: ").strip()

    if not question:
        print("\nError: Please enter a question.")
        return

    print("\nRunning GymCoachAI...\n")

    result = gym_coach_graph.invoke(
        {
            "question": question,
            "rag_results": [],
            "web_results": [],
        }
    )

    route = result.get("route", "unknown")
    rag_results = result.get("rag_results", [])
    web_results = result.get("web_results", [])
    answer = result.get("answer", "")
    error = result.get("error")

    print("========== AGENT DEBUG ==========\n")
    print(f"Selected route: {route}")
    print(f"RAG results: {len(rag_results)}")
    print(f"Web results: {len(web_results)}")

    if error:
        print(f"Internal warning: {error}")

    print("\n========== FINAL ANSWER ==========\n")
    print(answer or "The workflow completed without producing an answer.")
    print("\n==================================\n")


if __name__ == "__main__":
    main()
