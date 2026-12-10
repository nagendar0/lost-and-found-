"""Structured JSON output schemas for LLM calls."""

from pydantic import BaseModel, Field


class ComparisonResult(BaseModel):
    """Stage 2 Gemini Vision comparison output."""

    same_item_probability: float = Field(ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list, max_length=6)
    conflicts: list[str] = Field(default_factory=list, max_length=6)


class GeneratedQuestions(BaseModel):
    """Verifier question generation output (exactly 3 questions + server-only answer key)."""

    questions: list[str] = Field(min_length=3, max_length=3)
    answer_key: list[str] = Field(min_length=3, max_length=3)


class JudgeVerdict(BaseModel):
    """Verifier judge output (server decides pass/fail from correct_count & confidence)."""

    correct_count: int = Field(ge=0, le=3)
    confidence: float = Field(ge=0.0, le=1.0)
    per_question_verdict: list[bool] = Field(min_length=3, max_length=3)
