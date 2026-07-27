from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


GoalName = Literal[
    "general_fitness",
    "muscle_gain",
    "fat_loss",
    "strength",
    "endurance",
]
ExperienceName = Literal["beginner", "intermediate", "advanced"]
CommunicationStyle = Literal["balanced", "direct", "supportive"]
DetailLevel = Literal["brief", "standard", "detailed"]
MotivationStyle = Literal["encouraging", "accountability", "analytical"]
ConfidenceLevel = Literal["low", "medium", "high"]
SourceKind = Literal["research", "web"]
ConversationRole = Literal["user", "assistant"]


class ApiModel(BaseModel):
    """Base model with strict, predictable API behaviour."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProfilePayload(ApiModel):
    name: str = Field(default="", max_length=80)
    age: int | None = Field(default=None, ge=13, le=100)
    goal: GoalName = "general_fitness"
    experience_level: ExperienceName = "beginner"
    training_days_per_week: int = Field(default=3, ge=1, le=7)
    session_minutes: int = Field(default=60, ge=15, le=180)
    equipment: list[str] = Field(default_factory=list, max_length=30)
    limitations: list[str] = Field(default_factory=list, max_length=30)
    notes: str = Field(default="", max_length=1_000)
    communication_style: CommunicationStyle = "balanced"
    detail_level: DetailLevel = "standard"
    motivation_style: MotivationStyle = "encouraging"
    confidence_level: ConfidenceLevel = "medium"
    consistency_barrier: str = Field(default="", max_length=300)

    @field_validator("equipment", "limitations")
    @classmethod
    def clean_list_items(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw_value in values:
            value = str(raw_value or "").strip()[:100]
            key = value.casefold()
            if not value or key in seen:
                continue
            cleaned.append(value)
            seen.add(key)
        return cleaned


class ConversationTurn(ApiModel):
    role: ConversationRole
    content: str = Field(min_length=1, max_length=2_000)


class CoachRequest(ApiModel):
    question: str = Field(min_length=1, max_length=2_000)
    profile: ProfilePayload | None = None
    workout_plan_summary: str = Field(default="", max_length=2_000)
    recent_messages: list[ConversationTurn] = Field(
        default_factory=list,
        max_length=8,
    )


class SourceReference(ApiModel):
    label: str = Field(min_length=1, max_length=30)
    kind: SourceKind
    title: str = Field(min_length=1, max_length=300)
    publisher: str = Field(default="", max_length=200)
    publication_year: int | None = Field(default=None, ge=1900, le=2100)
    page_number: int | None = Field(default=None, ge=1)
    url: str = Field(default="", max_length=2_000)
    evidence_type: str = Field(default="", max_length=100)
    score: float | None = Field(default=None, ge=0.0, le=1.0)


class CoachResponse(ApiModel):
    answer: str
    route: str
    safety_level: str
    safety_categories: list[str]
    sources: list[SourceReference]
    error: str | None = None


class HealthResponse(ApiModel):
    status: Literal["ok", "degraded"]
    app_name: str
    app_version: str
    ai_provider_configured: bool
    web_search_configured: bool
    trusted_index_present: bool
