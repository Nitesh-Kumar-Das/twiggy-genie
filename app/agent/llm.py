import asyncio
import logging
import time
import uuid
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from datetime import time as day_time
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from openai import APIConnectionError, AsyncOpenAI, InternalServerError, RateLimitError

from app import clock
from app.config import settings

log = logging.getLogger(__name__)

RETRY_DELAYS_SECONDS = (1.0, 4.0)
TIMEOUT_SECONDS = 60.0
NO_KEY = "unset"
TRANSIENT = (APIConnectionError, RateLimitError, InternalServerError)
STREAM_REQUEST = httpx.Request("POST", "/chat/completions")
QUOTA_ZONE = ZoneInfo("America/Los_Angeles")

spent_until: dict[str, datetime] = {}


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str | None = None
    model: str = ""


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    return (
        prompt_tokens * settings.llm_price_in_per_mtok
        + completion_tokens * settings.llm_price_out_per_mtok
    ) / 1_000_000


def next_quota_day(now: datetime) -> datetime:
    tomorrow = now.astimezone(QUOTA_ZONE).date() + timedelta(days=1)
    return datetime.combine(tomorrow, day_time.min, QUOTA_ZONE).astimezone(UTC)


def _is_daily_limit(err: Exception) -> bool:
    if not isinstance(err, RateLimitError):
        return False
    try:
        body: Any = err.body[0] if isinstance(err.body, list) else err.body
        details = body.get("error", body)["details"]
        names = [v["quotaId"] for detail in details for v in detail.get("violations", [])]
        return any("PerDay" in name for name in names)
    except (AttributeError, IndexError, KeyError, TypeError):
        return False


def _is_spent(model: str) -> bool:
    return model in spent_until and clock.now() < spent_until[model]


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
        main = settings.llm_model
        backup = settings.llm_fallback_model
        self.fallback = "" if model or backup == main else backup
        self.model = model or (self.fallback if self.fallback and _is_spent(main) else main)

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
        delays = list(RETRY_DELAYS_SECONDS)
        while True:
            try:
                return await self._create(messages, tools)
            except TRANSIENT as err:
                if self.fallback and _is_daily_limit(err):
                    spent_until[self.model] = next_quota_day(clock.now())
                    if self.model == self.fallback:
                        raise
                    log.warning("%s hit its daily limit: using %s", self.model, self.fallback)
                    self.model, delays = self.fallback, list(RETRY_DELAYS_SECONDS)
                    continue
                if not delays:
                    raise
                delay = delays.pop(0)
                log.info("retrying LLM call in %.0f s after %s", delay, type(err).__name__)
                await asyncio.sleep(delay)

    async def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], reply: Reply
    ) -> AsyncIterator[str]:
        calls: dict[int | str, dict[str, Any]] = {}
        try:
            chunks = await self._open(messages, tools)
            reply.model = self.model
            async for chunk in chunks:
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
