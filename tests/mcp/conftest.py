import json
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp_types import CallToolResult

from app.main import app

McpFactory = Callable[[str], AbstractAsyncContextManager[Client]]


@asynccontextmanager
async def _connect(token: str) -> AsyncIterator[Client]:
    transport = httpx2.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(
        transport=transport, base_url="http://test", headers=headers
    ) as h:
        async with Client(streamable_http_client("http://test/mcp", http_client=h)) as c:
            yield c


@pytest.fixture
def mcp_client(client: httpx.AsyncClient) -> McpFactory:
    return _connect


async def new_token(client: httpx.AsyncClient, **profile: Any) -> str:
    body = {"diet": "veg", "allergens": [], "city": "Bengaluru"} | profile
    response = await client.post("/api/eval/token", json=body)
    assert response.status_code == 200, response.text
    return response.json()["token"]


def ok(result: CallToolResult) -> dict[str, Any]:
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content


def error_code(result: CallToolResult) -> str:
    assert result.is_error, result.structured_content
    error = json.loads(result.content[0].text)["error"]
    assert error["message"] and error["hint"], error
    return error["code"]
