import asyncio
import logging
import time
import uuid
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx
from openai import APIConnectionError, AsyncOpenAI, InternalServerError, RateLimitError

from app.config import settings

log = logging.getLogger(__name__)

RETRY_DELAYS_SECONDS = (1.0, 4.0)
TIMEOUT_SECONDS = 60.0
NO_KEY = "unset"
TRANSIENT = (APIConnectionError, RateLimitError, InternalServerError)
STREAM_REQUEST = httpx.Request("POST", "/chat/completions")


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str | None = None


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    return (
        prompt_tokens * settings.llm_price_in_per_mtok
        + completion_tokens * settings.llm_price_out_per_mtok
    ) / 1_000_000


def _add_tool_delta(calls: dict[int | str, dict[str, Any]], delta: Any) -> None:
    key = delta.index if delta.index is not None else delta.id or next(reversed(calls), 0)
    entry = calls.setdefault(
        key, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
    )
    if delta.id:
        entry["id"] = delta.id
    if delta.function and delta.function.name:
        entry["function"]["name"] += delta.function.name
    if delta.function and delta.function.arguments:
        entry["function"]["arguments"] += delta.function.arguments
    extra = (delta.model_extra or {}).get("extra_content")
    if extra:
        entry["extra_content"] = extra


class RateGate:
    def __init__(self) -> None:
        self.calls: deque[float] = deque()
        self.lock = asyncio.Lock()

    async def wait(self, per_minute: int) -> None:
        if per_minute <= 0:
            return
        async with self.lock:
            now = time.monotonic()
            while self.calls and self.calls[0] <= now - 60:
                self.calls.popleft()
            if len(self.calls) >= per_minute:
                await asyncio.sleep(self.calls.popleft() + 60 - now)
            self.calls.append(time.monotonic())


rate_gate = RateGate()


class LLM:
    def __init__(self, client: AsyncOpenAI | None = None, model: str | None = None) -> None:
        self.client = client or AsyncOpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key or NO_KEY,
            max_retries=0,
            timeout=TIMEOUT_SECONDS,
        )
        self.model = model or settings.llm_model

    async def _create(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        await rate_gate.wait(settings.llm_requests_per_minute)
        return await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools,
            max_tokens=settings.llm_max_tokens,
            stream=True,
            stream_options={"include_usage": True},
        )

    async def _open(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        for delay in RETRY_DELAYS_SECONDS:
            try:
                return await self._create(messages, tools)
            except TRANSIENT as err:
                log.info("retrying LLM call in %.0f s after %s", delay, type(err).__name__)
                await asyncio.sleep(delay)
        return await self._create(messages, tools)

    async def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], reply: Reply
    ) -> AsyncIterator[str]:
        calls: dict[int | str, dict[str, Any]] = {}
        try:
            async for chunk in await self._open(messages, tools):
                if chunk.usage:
                    reply.prompt_tokens += chunk.usage.prompt_tokens or 0
                    reply.completion_tokens += chunk.usage.completion_tokens or 0
                for choice in chunk.choices:
                    reply.finish_reason = choice.finish_reason or reply.finish_reason
                    if choice.delta.content:
                        reply.text += choice.delta.content
                        yield choice.delta.content
                    for delta in choice.delta.tool_calls or []:
                        _add_tool_delta(calls, delta)
        except httpx.TransportError as err:
            message = f"the reply stream broke: {type(err).__name__}"
            raise APIConnectionError(message=message, request=STREAM_REQUEST) from err
        reply.tool_calls = list(calls.values())
        for call in reply.tool_calls:
            call["id"] = call["id"] or f"call_{uuid.uuid4().hex[:16]}"
