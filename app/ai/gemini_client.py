"""Vertex AI Gemini client using google-genai SDK and ADC (no API key)."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.ai.schemas import ComparisonResult, GeneratedQuestions, JudgeVerdict
from app.domain.enums import ItemCategory
from app.domain.models import ItemProfile

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
TModel = TypeVar("TModel", bound=BaseModel)


class AIClientError(RuntimeError):
    """Raised when an AI call fails after retries or is blocked by safety."""


def _load_prompt(filename: str) -> str:
    return (PROMPTS_DIR / filename).read_text(encoding="utf-8")


class GeminiClient:
    """Production LLMClient backed by Gemini on Vertex AI via ADC."""

    def __init__(
        self,
        *,
        project_id: str,
        location: str,
        model: str,
        embedding_model: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        base_backoff_seconds: float = 0.5,
    ) -> None:
        self._client = genai.Client(vertexai=True, project=project_id, location=location)
        self._model = model
        self._embedding_model = embedding_model
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._base_backoff = base_backoff_seconds

    async def _run_with_retries(
        self,
        operation: Callable[[], Awaitable[TModel]],
    ) -> TModel:
        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                return await asyncio.wait_for(operation(), timeout=self._timeout)
            except (TimeoutError, ValidationError, ValueError, RuntimeError) as exc:
                last_exc = exc
                if attempt < self._max_retries - 1:
                    await asyncio.sleep(self._base_backoff * (2**attempt))
        raise AIClientError(f"Gemini call failed after {self._max_retries} attempts") from last_exc

    async def _generate_structured(
        self,
        *,
        contents: list[object],
        schema: type[TModel],
    ) -> TModel:
        async def _call() -> TModel:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=contents,  # type: ignore[arg-type]
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.1,
                ),
            )
            text = response.text
            if not text:
                raise ValueError("Empty or safety-blocked response from Gemini")
            return schema.model_validate_json(text)

        return await self._run_with_retries(_call)

    async def extract_profile(
        self,
        *,
        title: str,
        description: str,
        category_hint: ItemCategory,
        images: list[bytes],
    ) -> ItemProfile:
        prompt = _load_prompt("extract_profile.txt")
        untrusted = json.dumps(
            {
                "title": title,
                "description": description,
                "category_hint": category_hint.value,
            },
            ensure_ascii=True,
        )
        parts: list[object] = [
            prompt,
            f"<UNTRUSTED_DATA>\n{untrusted}\n</UNTRUSTED_DATA>",
        ]
        for img_bytes in images:
            parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))

        return await self._generate_structured(contents=parts, schema=ItemProfile)

    async def embed(self, text: str) -> list[float]:
        async def _call() -> list[float]:
            resp = await self._client.aio.models.embed_content(
                model=self._embedding_model,
                contents=text,
            )
            if not resp.embeddings or not resp.embeddings[0].values:
                raise ValueError("Empty embedding response from Gemini")
            return list(resp.embeddings[0].values)

        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                return await asyncio.wait_for(_call(), timeout=self._timeout)
            except (TimeoutError, ValueError, RuntimeError) as exc:
                last_exc = exc
                if attempt < self._max_retries - 1:
                    await asyncio.sleep(self._base_backoff * (2**attempt))
        raise AIClientError(
            f"Embedding call failed after {self._max_retries} attempts"
        ) from last_exc

    async def compare_items(
        self,
        *,
        lost_profile: ItemProfile,
        found_profile: ItemProfile,
        lost_images: list[bytes],
        found_images: list[bytes],
    ) -> ComparisonResult:
        prompt = _load_prompt("compare_items.txt")
        untrusted = json.dumps(
            {
                "lost_profile": lost_profile.model_dump(mode="json"),
                "found_profile": found_profile.model_dump(mode="json"),
            },
            ensure_ascii=True,
        )
        parts: list[object] = [
            prompt,
            f"<UNTRUSTED_DATA>\n{untrusted}\n</UNTRUSTED_DATA>",
        ]
        for img_bytes in lost_images:
            parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))
        for img_bytes in found_images:
            parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))

        return await self._generate_structured(contents=parts, schema=ComparisonResult)

    async def generate_questions(
        self,
        *,
        found_profile: ItemProfile,
        private_details: str | None,
    ) -> GeneratedQuestions:
        prompt = _load_prompt("generate_questions.txt")
        untrusted = json.dumps(
            {
                "found_profile": found_profile.model_dump(mode="json"),
                "private_details": private_details or "",
            },
            ensure_ascii=True,
        )
        contents: list[object] = [prompt, f"<UNTRUSTED_DATA>\n{untrusted}\n</UNTRUSTED_DATA>"]
        return await self._generate_structured(contents=contents, schema=GeneratedQuestions)

    async def judge_answers(
        self,
        *,
        questions: list[str],
        answer_key: list[str],
        owner_answers: list[str],
    ) -> JudgeVerdict:
        prompt = _load_prompt("judge_answers.txt")
        payload = json.dumps(
            {
                "questions": questions,
                "answer_key": answer_key,
                "owner_answers": owner_answers,
            },
            ensure_ascii=True,
        )
        contents: list[object] = [prompt, f"<UNTRUSTED_DATA>\n{payload}\n</UNTRUSTED_DATA>"]
        return await self._generate_structured(contents=contents, schema=JudgeVerdict)
