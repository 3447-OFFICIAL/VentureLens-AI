"""The only module that talks to Claude."""

from collections import Counter
from collections.abc import AsyncIterator

import anthropic
from pydantic import BaseModel

from ..core.config import settings

# Models that accept server-side refusal fallbacks.
FALLBACK_MODELS = ("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5", "claude-sonnet-5-6")
MAX_TOKENS = 16000


class LLMError(Exception):
    pass


class Claude:
    def __init__(self, client: anthropic.AsyncAnthropic | None = None):
        self.client = client or anthropic.AsyncAnthropic(
            api_key=settings.ANTHROPIC_API_KEY, timeout=180, max_retries=3)
        self.model = settings.LLM_MODEL
        self.usage: Counter = Counter()

    def _request(self, system: str, prompt: str) -> dict:
        request = {
            "model": self.model, "max_tokens": MAX_TOKENS, "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"effort": settings.LLM_EFFORT},
        }
        if self.model.startswith(FALLBACK_MODELS):
            request |= {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        return request

    def _check(self, response) -> None:
        self.usage["input_tokens"] += response.usage.input_tokens
        self.usage["output_tokens"] += response.usage.output_tokens
        if response.stop_reason != "end_turn":
            raise LLMError(f"Claude stopped early: {response.stop_reason}")

    async def structured(self, system: str, prompt: str, schema: type[BaseModel]) -> BaseModel:
        response = await self.client.beta.messages.parse(**self._request(system, prompt), output_format=schema)
        self._check(response)
        if response.parsed_output is None:
            raise LLMError("Claude returned no structured output")
        return response.parsed_output

    async def text(self, system: str, prompt: str) -> str:
        response = await self.client.beta.messages.create(**self._request(system, prompt))
        self._check(response)
        return "".join(block.text for block in response.content if block.type == "text")

    async def stream(self, system: str, prompt: str) -> AsyncIterator[str]:
        async with self.client.beta.messages.stream(**self._request(system, prompt)) as stream:
            async for piece in stream.text_stream:
                yield piece
            self._check(await stream.get_final_message())


def get_llm() -> Claude | None:
    """None until a key is configured; callers then show evidence without analysis."""
    return Claude() if settings.ANTHROPIC_API_KEY else None
