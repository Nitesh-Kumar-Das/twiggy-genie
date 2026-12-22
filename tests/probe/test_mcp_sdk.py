import json

import httpx

INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "probe", "version": "0"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


async def eval_token(client: httpx.AsyncClient) -> str:
    response = await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})
    return response.json()["token"]


async def test_post_mcp_answers_initialize_without_redirect(client: httpx.AsyncClient) -> None:
    headers = MCP_HEADERS | {"Authorization": f"Bearer {await eval_token(client)}"}
    response = await client.post("/mcp", json=INIT, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["result"]["serverInfo"]["name"] == "twiggy"


async def test_mcp_without_token_is_401_before_any_tool(client: httpx.AsyncClient) -> None:
    response = await client.post("/mcp", json=INIT, headers=MCP_HEADERS)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


async def test_mcp_with_bad_token_is_401(client: httpx.AsyncClient) -> None:
    headers = MCP_HEADERS | {"Authorization": "Bearer not-a-real-token"}
    response = await client.post("/mcp", json=INIT, headers=headers)
    assert response.status_code == 401


async def test_rest_routes_still_win_over_the_mcp_mount(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert json.loads(response.text)["ok"] is True


async def test_trailing_slash_post_redirects_to_mcp_keeping_the_method(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post("/mcp/", json=INIT, headers=MCP_HEADERS)
    assert response.status_code == 307
    assert response.headers["location"].endswith("/mcp")
