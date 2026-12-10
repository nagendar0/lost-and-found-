"""Deterministic offline FakeLLMClient for unit and integration tests."""

import hashlib
import math
import re

from app.ai.schemas import ComparisonResult, GeneratedQuestions, JudgeVerdict
from app.domain.enums import ItemCategory
from app.domain.models import ItemProfile

KNOWN_COLORS = ("black", "brown", "blue", "red", "silver", "white", "green", "gold", "gray")
KNOWN_BRANDS = ("apple", "samsung", "fossil", "sony", "nike", "yale", "dell", "hp", "casio")
KNOWN_MATERIALS = ("leather", "metal", "plastic", "fabric", "canvas", "glass")


def _deterministic_embedding(text: str, dims: int = 16) -> list[float]:
    vec = [0.0] * dims
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = digest[0] % dims
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return [1.0 / math.sqrt(dims)] * dims
    return [v / norm for v in vec]


class FakeLLMClient:
    """Deterministic LLMClient test double with zero network calls."""

    def __init__(self) -> None:
        self.compare_calls: int = 0
        self.extract_calls: int = 0

    async def extract_profile(
        self,
        *,
        title: str,
        description: str,
        category_hint: ItemCategory,
        images: list[bytes],
    ) -> ItemProfile:
        self.extract_calls += 1
        combined = f"{title} {description}".lower()
        colors = [c for c in KNOWN_COLORS if c in combined]
        brand = next((b.capitalize() for b in KNOWN_BRANDS if b in combined), None)
        material = next((m for m in KNOWN_MATERIALS if m in combined), None)
        contains_sensitive = any(
            k in combined for k in ("aadhaar", "passport", "credit card", "id")
        )
        marks = ["scratch"] if "scratch" in combined else []
        color_label = ", ".join(colors) or "unspecified"
        summary = f"{category_hint.value} item: {title.strip()}. Colors: {color_label}."
        return ItemProfile(
            category=category_hint,
            colors=colors,
            brand=brand,
            material=material,
            distinctive_marks=marks,
            visible_text=[],
            condition="used" if "scratch" in combined else "good",
            search_summary=summary,
            safety_flag=False,
            contains_sensitive_info=contains_sensitive,
        )

    async def embed(self, text: str) -> list[float]:
        return _deterministic_embedding(text)

    async def compare_items(
        self,
        *,
        lost_profile: ItemProfile,
        found_profile: ItemProfile,
        lost_images: list[bytes],
        found_images: list[bytes],
    ) -> ComparisonResult:
        self.compare_calls += 1
        reasons: list[str] = []
        conflicts: list[str] = []
        score = 0.25

        if lost_profile.category == found_profile.category:
            score += 0.25
            reasons.append(f"Matching category: {lost_profile.category.value}")
        else:
            conflicts.append("Category mismatch")

        common_colors = set(lost_profile.colors) & set(found_profile.colors)
        if common_colors:
            score += 0.25
            reasons.append(f"Shared colors: {', '.join(sorted(common_colors))}")
        elif lost_profile.colors and found_profile.colors:
            score -= 0.30
            conflicts.append("Color mismatch")

        if lost_profile.brand and found_profile.brand:
            if lost_profile.brand.lower() == found_profile.brand.lower():
                score += 0.20
                reasons.append(f"Matching brand: {lost_profile.brand}")
            else:
                score -= 0.35
                conflicts.append("Brand mismatch")

        prob = max(0.0, min(1.0, score))
        return ComparisonResult(
            same_item_probability=prob,
            reasons=reasons,
            conflicts=conflicts,
        )

    async def generate_questions(
        self,
        *,
        found_profile: ItemProfile,
        private_details: str | None,
    ) -> GeneratedQuestions:
        secret = (private_details or "standard lining").strip()
        return GeneratedQuestions(
            questions=[
                "What specific private detail or item is inside or attached?",
                "What is the primary color or brand of the item?",
                "Are there any distinctive marks or scratches on it?",
            ],
            answer_key=[
                secret,
                ", ".join(found_profile.colors) or (found_profile.brand or "unknown"),
                ", ".join(found_profile.distinctive_marks) or "none",
            ],
        )

    async def judge_answers(
        self,
        *,
        questions: list[str],
        answer_key: list[str],
        owner_answers: list[str],
    ) -> JudgeVerdict:
        verdicts: list[bool] = []
        for expected, actual in zip(answer_key, owner_answers, strict=True):
            exp_tokens = {t for t in re.findall(r"[a-z0-9]+", expected.lower()) if len(t) > 1}
            act_tokens = {t for t in re.findall(r"[a-z0-9]+", actual.lower()) if len(t) > 1}
            verdicts.append(bool(exp_tokens and (exp_tokens & act_tokens)))

        correct = sum(1 for v in verdicts if v)
        confidence = 0.9 if correct >= 2 else 0.85
        return JudgeVerdict(
            correct_count=correct,
            confidence=confidence,
            per_question_verdict=verdicts,
        )
