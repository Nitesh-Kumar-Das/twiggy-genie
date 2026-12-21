from typing import Any

import httpx


def signup_body(**overrides: Any) -> dict[str, Any]:
    body = {
        "email": "asha@example.com",
        "password": "correct horse",
        "name": "Asha",
        "city": "Bengaluru",
        "address_text": "12 MG Road",
        "diet": "veg",
        "allergens": ["peanut"],
        "default_budget": 400,
    }
    return body | overrides


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def me(client: httpx.AsyncClient, token: str) -> httpx.Response:
    return await client.get("/api/me", headers=bearer(token))


async def eval_headers(client: httpx.AsyncClient, **body: Any) -> dict[str, str]:
    response = await client.post("/api/eval/token", json=body)
    return bearer(response.json()["token"])


async def search(client: httpx.AsyncClient, headers: dict[str, str], **params: Any) -> dict:
    response = await client.get("/api/restaurants", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def add_item(client: httpx.AsyncClient, headers: dict[str, str], dish_id: str, **body: Any):
    return await client.post("/api/cart/items", json={"dish_id": dish_id, **body}, headers=headers)
