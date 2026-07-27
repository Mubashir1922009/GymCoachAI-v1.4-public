"""Optional manual Tavily smoke check.

This module is deliberately guarded so test discovery and imports never consume
provider quota. Prefer the deterministic offline suite for normal validation.
"""

from tools.search import internet_search


def main() -> None:
    results = internet_search("Latest official physical activity guidance")
    if not results:
        print("No configured web results were returned.")
        return
    for index, result in enumerate(results, start=1):
        print(f"Result {index}: {result['title']} — {result['url']}")


if __name__ == "__main__":
    main()
