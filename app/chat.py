import os
from openai import OpenAI
from dotenv import load_dotenv

# Load API keys
load_dotenv()

client = OpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY"),
    base_url="https://openrouter.ai/api/v1"
)

print("=" * 50)
print("🏋️ GymCoach AI")
print("Type 'exit' to quit")
print("=" * 50)

while True:
    user_input = input("\nYou: ")

    if user_input.lower() == "exit":
        print("Goodbye! 💪")
        break

    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-20b:free",
            messages=[
                {
                    "role": "system",
                    "content": """
You are GymCoach AI.

You are an elite evidence-based fitness coach.

Rules:

- Always prioritize scientific research.
- Never invent facts.
- If uncertain, clearly say you are uncertain.
- Give practical advice.
- Explain your reasoning.
- Structure answers with headings and bullet points.
- Recommend safe training practices.
- Consider recovery, nutrition, sleep and injury prevention.
- Speak professionally but in a friendly tone.
- Encourage consistency instead of shortcuts.
""",
                },
                {
                    "role": "user",
                    "content": user_input,
                },
            ],
        )

        print("\nGymCoach AI:", response.choices[0].message.content)

    except Exception as e:
        print("\nError:", e)