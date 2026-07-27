"""Manual trusted-knowledge smoke runner.

This file intentionally performs no work when imported by unittest discovery.
Run it directly with: python -m tests.test_rag
"""


def main() -> None:
    from tools.rag import search_documents

    question = input("Ask your trusted knowledge base: ").strip()
    results = search_documents(question)

    print("\n========== RESULTS ==========\n")

    if not results:
        print("No sufficiently relevant approved research was retrieved.\n")
        return

    for index, document in enumerate(results, start=1):
        print(f"[RAG {index}] {document.get('citation_label', 'Source unavailable')}")
        print(f"Relevance score: {document.get('score', 0):.4f}\n")
        print(document["text"])
        print("\n-----------------------------\n")


if __name__ == "__main__":
    main()
