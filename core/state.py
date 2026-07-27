from typing import Literal, TypedDict

from core.profile import UserProfile


RouteName = Literal[
    "direct",
    "rag",
    "web",
    "both",
]


class ConversationTurn(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class AgentState(TypedDict, total=False):
    """Shared information passed between every LangGraph node."""

    question: str
    profile: UserProfile
    profile_is_configured: bool
    workout_plan_summary: str
    recent_messages: list[ConversationTurn]
    route: RouteName
    rag_results: list[dict]
    web_results: list[dict]
    answer: str
    error: str
