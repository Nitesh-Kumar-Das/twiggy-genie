import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import httpx2
import pytest

from app.agent.llm import Reply
from app.api import chat as chat_api
from app.main import app

Step = Callable[[list[dict[str, Any]]], tuple[str, list[tuple[str, dict[str, Any]]]]]


class ScriptedLLM:
    def __init__(self, steps: list[Step]) -> None:
        self.steps = steps
        self.seen: list[list[dict[str, Any]]] = []

    async def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], reply: Reply
    ) -> AsyncIterator[str]:
        self.seen.append(messages)
        text, calls = self.steps.pop(0)(messages)
        reply.prompt_tokens, reply.completion_tokens = 100, 10
        reply.text = text
        reply.tool_calls = [
            {
                "id": f"c{len(self.seen)}_{n}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            for n, (name, args) in enumerate(calls)
        ]
        if text:
            yield text


def say(text: str) -> Step:
    return lambda messages: (text, [])


def use(*calls: tuple[str, dict[str, Any]]) -> Step:
    return lambda messages: ("", list(calls))


def last_preview_id(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "tool" and "confirmation_id" in message["content"]:
            return json.loads(message["content"])["confirmation_id"]
    raise AssertionError("no preview in messages")


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[Step]], ScriptedLLM]:
    def install(steps: list[Step]) -> ScriptedLLM:
        llm = ScriptedLLM(steps)
        app.dependency_overrides[chat_api.get_llm] = lambda: llm
        return llm

    app.dependency_overrides[chat_api.mcp_transport] = lambda: httpx2.ASGITransport(app=app)
    yield install
    app.dependency_overrides.clear()


def parse_events(body: str) -> list[tuple[str, Any]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "data" in fields:
            events.append((fields.get("event"), json.loads(fields["data"])))
    return events


async def chat(
    client: httpx.AsyncClient, headers: dict[str, str], **body: Any
) -> list[tuple[str, Any]]:
    response = await client.post("/api/chat", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return parse_events(response.text)


def named(events: list[tuple[str, Any]], name: str) -> list[Any]:
    return [data for event, data in events if event == name]
