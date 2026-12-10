"""Unit tests for GeminiClient using a mocked google.genai.Client."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai.gemini_client import AIClientError, GeminiClient
from app.ai.schemas import ComparisonResult, GeneratedQuestions, JudgeVerdict
from app.domain.enums import ItemCategory
from app.domain.models import ItemProfile


def _build_mocked_client(
    *,
    generate_side_effect: list[object] | None = None,
    embed_side_effect: list[object] | None = None,
) -> GeminiClient:
    client = object.__new__(GeminiClient)
    client._model = "gemini-2.5-flash"
    client._embedding_model = "text-embedding-004"
    client._timeout = 1.0
    client._max_retries = 3
    client._base_backoff = 0.0

    mock_models = MagicMock()
    mock_models.generate_content = AsyncMock(side_effect=generate_side_effect or [])
    mock_models.embed_content = AsyncMock(side_effect=embed_side_effect or [])
    client._client = MagicMock(aio=MagicMock(models=mock_models))
    return client


async def test_gemini_client_structured_methods_and_embed() -> None:
    profile = ItemProfile(
        category=ItemCategory.WALLET,
        colors=["black"],
        brand="Fossil",
        search_summary="Black Fossil wallet",
    )
    comparison = ComparisonResult(
        same_item_probability=0.91,
        reasons=["Matching brand"],
        conflicts=[],
    )
    questions = GeneratedQuestions(
        questions=["Q1?", "Q2?", "Q3?"],
        answer_key=["A1", "A2", "A3"],
    )
    verdict = JudgeVerdict(
        correct_count=3,
        confidence=0.95,
        per_question_verdict=[True, True, True],
    )

    client = _build_mocked_client(
        generate_side_effect=[
            SimpleNamespace(text=profile.model_dump_json()),
            SimpleNamespace(text=comparison.model_dump_json()),
            SimpleNamespace(text=questions.model_dump_json()),
            SimpleNamespace(text=verdict.model_dump_json()),
        ],
        embed_side_effect=[
            SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3])]),
        ],
    )

    got_profile = await client.extract_profile(
        title="Wallet",
        description="Black Fossil wallet",
        category_hint=ItemCategory.WALLET,
        images=[b"jpeg-bytes"],
    )
    assert got_profile.brand == "Fossil"

    got_cmp = await client.compare_items(
        lost_profile=profile,
        found_profile=profile,
        lost_images=[b"l"],
        found_images=[b"f"],
    )
    assert got_cmp.same_item_probability == pytest.approx(0.91)

    got_q = await client.generate_questions(found_profile=profile, private_details="Card")
    assert len(got_q.questions) == 3

    got_v = await client.judge_answers(
        questions=got_q.questions,
        answer_key=got_q.answer_key,
        owner_answers=["A1", "A2", "A3"],
    )
    assert got_v.correct_count == 3

    got_emb = await client.embed("Black Fossil wallet")
    assert got_emb == [0.1, 0.2, 0.3]


async def test_gemini_client_retries_safety_block_and_raises() -> None:
    # Empty response text (safety block) on all 3 attempts -> AIClientError
    blocked_client = _build_mocked_client(
        generate_side_effect=[
            SimpleNamespace(text=""),
            SimpleNamespace(text=None),
            SimpleNamespace(text=""),
        ]
    )
    with pytest.raises(AIClientError):
        await blocked_client.extract_profile(
            title="Test",
            description="Test desc",
            category_hint=ItemCategory.OTHER,
            images=[],
        )

    # Empty embedding on first attempt, valid on second -> succeeds
    retry_embed_client = _build_mocked_client(
        embed_side_effect=[
            SimpleNamespace(embeddings=[]),
            SimpleNamespace(embeddings=[SimpleNamespace(values=[0.5, 0.5])]),
        ]
    )
    assert await retry_embed_client.embed("hello") == [0.5, 0.5]
