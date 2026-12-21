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
