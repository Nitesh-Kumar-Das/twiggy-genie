import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from openai import AsyncOpenAI

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DAILY = (FIXTURES / "gemini_429_daily.json").read_text(encoding="utf-8")
MINUTE = (FIXTURES / "gemini_429_minute.json").read_text(encoding="utf-8")

Answer = Callable[[dict[str, Any]], httpx.Response]


def error(status: int, body: str = "") -> Answer:
    return lambda request: httpx.Response(status, text=body)


def _stream(delta: dict[str, Any]) -> httpx.Response:
    head = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "x"}
    chunk = head | {"choices": [{"index": 0, "delta": delta, "finish_reason": "stop"}]}
    body = f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n"
    return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})


def says(text: str) -> Answer:
    return lambda request: _stream({"content": text})


def uses(name: str, signature: str, **args: Any) -> Answer:
    def answer(request: dict[str, Any]) -> httpx.Response:
        found = {k: v(request["messages"]) if callable(v) else v for k, v in args.items()}
        call = {
            "index": 0,
            "id": f"call-{signature}",
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(found)},
            "extra_content": {"google": {"thought_signature": signature}},
        }
        return _stream({"tool_calls": [call]})

    return answer


class FakeGemini:
    def __init__(self, **answers: list[Answer]) -> None:
        self.answers = {name.replace("_", "-"): steps for name, steps in answers.items()}
        self.requests: list[dict[str, Any]] = []
        self.client = AsyncOpenAI(
            base_url="https://llm.invalid/",
            api_key="test",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(self._reply)),
        )

    def _reply(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        return self.answers[body["model"]].pop(0)(body)

    @property
    def models(self) -> list[str]:
        return [request["model"] for request in self.requests]
