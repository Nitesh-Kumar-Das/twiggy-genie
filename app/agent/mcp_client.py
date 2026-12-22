import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from mcp import Client, RequestTimeoutError
from mcp.client.streamable_http import streamable_http_client

from app.config import settings

TOOL_TIMEOUT_SECONDS = 15.0

_openai_tools: list[dict[str, Any]] = []


class McpTools:
    def __init__(self, client: Client) -> None:
        self.client = client

    async def openai_tools(self) -> list[dict[str, Any]]:
        if not _openai_tools:
            listed = await self.client.list_tools()
            _openai_tools.extend(
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description or "",
                        "parameters": t.input_schema,
                    },
                }
                for t in listed.tools
            )
        return _openai_tools

    async def call(self, name: str, args: dict[str, Any]) -> tuple[bool, str]:
        try:
            result = await self.client.call_tool(
                name, args, read_timeout_seconds=TOOL_TIMEOUT_SECONDS
            )
        except RequestTimeoutError:
            return False, json.dumps({"error": {"code": "TOOL_TIMEOUT", "message": name}})
        text = "".join(block.text for block in result.content if block.type == "text")
        return not result.is_error, text


@asynccontextmanager
async def connect(
    token: str, transport: httpx2.AsyncBaseTransport | None = None
) -> AsyncIterator[McpTools]:
    base = settings.public_base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(transport=transport, headers=headers, timeout=30) as http:
        async with Client(streamable_http_client(f"{base}/mcp", http_client=http)) as client:
            yield McpTools(client)
