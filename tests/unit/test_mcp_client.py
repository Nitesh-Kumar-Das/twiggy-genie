import asyncio
import json
from types import SimpleNamespace as NS

from mcp import RequestTimeoutError

from app.agent import mcp_client
from app.agent.mcp_client import TOOL_TIMEOUT_SECONDS, McpTools


class FakeClient:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.kwargs: dict = {}

    async def call_tool(self, name, args, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return NS(content=[NS(type="text", text='{"total": 1}')], is_error=False)

    async def list_tools(self):
        await asyncio.sleep(0)
        return NS(tools=[NS(name="view_cart", description="cart", input_schema={})])


async def test_T11_tool_call_has_a_15_second_timeout() -> None:
    client = FakeClient()
    assert await McpTools(client).call("view_cart", {}) == (True, '{"total": 1}')
    assert TOOL_TIMEOUT_SECONDS == 15
    assert client.kwargs["read_timeout_seconds"] == TOOL_TIMEOUT_SECONDS


async def test_T11_tool_timeout_comes_back_as_an_error_for_the_model() -> None:
    client = FakeClient(RequestTimeoutError(408, "timed out"))
    ok, text = await McpTools(client).call("place_order", {})
    assert not ok
    assert json.loads(text)["error"]["code"] == "TOOL_TIMEOUT"


async def test_concurrent_first_calls_list_each_tool_once(monkeypatch) -> None:
    monkeypatch.setattr(mcp_client, "_openai_tools", [])
    tools = McpTools(FakeClient())
    first, second = await asyncio.gather(tools.openai_tools(), tools.openai_tools())
    assert [t["function"]["name"] for t in await tools.openai_tools()] == ["view_cart"]
    assert first == second
