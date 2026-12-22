import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from openai import APIConnectionError, AsyncOpenAI, InternalServerError, RateLimitError

from app.config import settings

RETRY_DELAY_SECONDS = 1.0
TRANSIENT = (APIConnectionError, RateLimitError, InternalServerError)


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    return (
        prompt_tokens * settings.llm_price_in_per_mtok
        + completion_tokens * settings.llm_price_out_per_mtok
    ) / 1_000_000


def _add_tool_delta(calls: dict[int, dict[str, Any]], delta: Any) -> None:
    entry = calls.setdefault(
        delta.index, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
    )
    if delta.id:
        entry["id"] = delta.id
    if delta.function and delta.function.name:
        entry["function"]["name"] += delta.function.name
    if delta.function and delta.function.arguments:
        entry["function"]["arguments"] += delta.function.arguments


class LLM:
    def __init__(self, client: AsyncOpenAI | None = None, model: str | None = None) -> None:
        self.client = client or AsyncOpenAI(
            base_url=settings.llm_base_url, api_key=settings.llm_api_key, max_retries=0
        )
        self.model = model or settings.llm_model

    async def _create(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        return await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools,
            max_tokens=settings.llm_max_tokens,
            stream=True,
            stream_options={"include_usage": True},
        )

    async def _open(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        try:
            return await self._create(messages, tools)
        except TRANSIENT:
            await asyncio.sleep(RETRY_DELAY_SECONDS)
        return await self._create(messages, tools)

    async def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], reply: Reply
    ) -> AsyncIterator[str]:
        calls: dict[int, dict[str, Any]] = {}
        async for chunk in await self._open(messages, tools):
            if chunk.usage:
                reply.prompt_tokens += chunk.usage.prompt_tokens
                reply.completion_tokens += chunk.usage.completion_tokens
            for choice in chunk.choices:
                if choice.delta.content:
                    reply.text += choice.delta.content
                    yield choice.delta.content
                for delta in choice.delta.tool_calls or []:
                    _add_tool_delta(calls, delta)
        reply.tool_calls = [calls[i] for i in sorted(calls)]
        for number, call in enumerate(reply.tool_calls):
            call["id"] = call["id"] or f"call_{number}"
