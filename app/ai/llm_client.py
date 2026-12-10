"""LLMClient protocol defining all AI capabilities needed by agents."""

from typing import Protocol

from app.ai.schemas import ComparisonResult, GeneratedQuestions, JudgeVerdict
from app.domain.enums import ItemCategory
from app.domain.models import ItemProfile


class LLMClient(Protocol):
    """Port for multimodal extraction, embeddings, vision comparison, and verification."""

    async def extract_profile(
        self,
        *,
        title: str,
        description: str,
        category_hint: ItemCategory,
        images: list[bytes],
    ) -> ItemProfile: ...

    async def embed(self, text: str) -> list[float]: ...

    async def compare_items(
        self,
        *,
        lost_profile: ItemProfile,
        found_profile: ItemProfile,
        lost_images: list[bytes],
        found_images: list[bytes],
    ) -> ComparisonResult: ...

    async def generate_questions(
        self,
        *,
        found_profile: ItemProfile,
        private_details: str | None,
    ) -> GeneratedQuestions: ...

    async def judge_answers(
        self,
        *,
        questions: list[str],
        answer_key: list[str],
        owner_answers: list[str],
    ) -> JudgeVerdict: ...
