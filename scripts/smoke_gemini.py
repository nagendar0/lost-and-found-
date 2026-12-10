"""Live Vertex AI Gemini smoke test script (uses ADC, no API key).

Usage:
    $env:GCP_PROJECT_ID="lost-and-found-69f1c"
    $env:GEMINI_LOCATION="global"
    python scripts/smoke_gemini.py
"""

import asyncio
import os
from io import BytesIO

from PIL import Image

from app.ai.gemini_client import GeminiClient
from app.domain.enums import ItemCategory


async def main() -> None:
    project_id = os.environ["GCP_PROJECT_ID"]
    location = os.environ.get("GEMINI_LOCATION", "global")
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    embedding_model = os.environ.get("GEMINI_EMBEDDING_MODEL", "text-embedding-004")

    client = GeminiClient(
        project_id=project_id,
        location=location,
        model=model,
        embedding_model=embedding_model,
    )

    buf = BytesIO()
    Image.new("RGB", (64, 64), color=(20, 20, 20)).save(buf, format="JPEG")
    profile = await client.extract_profile(
        title="Black leather wallet",
        description="Lost near metro station",
        category_hint=ItemCategory.WALLET,
        images=[buf.getvalue()],
    )
    print("Profile:", profile.model_dump())

    emb = await client.embed(profile.search_summary)
    print("Embedding dims:", len(emb))


if __name__ == "__main__":
    asyncio.run(main())
