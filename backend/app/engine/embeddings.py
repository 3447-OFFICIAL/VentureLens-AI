"""Optional meaning-based search with Voyage AI (Anthropic has no embeddings API).

Setting VOYAGE_API_KEY sends data room text to Voyage. Leave it unset to keep keyword search only.
"""

import math

import httpx

from ..core.config import settings

URL = "https://api.voyageai.com/v1/embeddings"
BATCH = 100


def enabled() -> bool:
    return bool(settings.VOYAGE_API_KEY)


async def embed(texts: list[str], input_type: str) -> list[list[float]]:
    """input_type is "document" or "query"."""
    vectors: list[list[float]] = []
    async with httpx.AsyncClient(timeout=30) as client:
        for start in range(0, len(texts), BATCH):
            response = await client.post(
                URL, headers={"Authorization": f"Bearer {settings.VOYAGE_API_KEY}"},
                json={"input": texts[start:start + BATCH], "model": settings.EMBEDDING_MODEL,
                      "input_type": input_type})
            response.raise_for_status()
            data = sorted(response.json()["data"], key=lambda item: item["index"])
            vectors += [item["embedding"] for item in data]
    return vectors


def cosine(a: list[float], b: list[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b, strict=False)) / norm if norm else 0.0
