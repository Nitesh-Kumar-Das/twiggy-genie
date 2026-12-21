from datetime import timedelta

import httpx
import psycopg
import pytest

from app.core.eta import CITY_POINTS
from tests.api.helpers import me
from tests.conftest import TEST_URL


async def eval_token(client: httpx.AsyncClient, **body) -> httpx.Response:
    return await client.post("/api/eval/token", json=body)


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
async def test_C1_every_diet_gets_a_working_token(client, diet) -> None:
    response = await eval_token(client, diet=diet, allergens=["peanut"], city="Mumbai", budget=600)
    assert response.status_code == 200
    assert set(response.json()) == {"token"}
    profile = (await me(client, response.json()["token"])).json()
    assert profile["diet"] == diet
    assert profile["allergens"] == ["peanut"]
    assert profile["city"] == "Mumbai"
    assert profile["default_budget"] == 600
    assert profile["is_eval"] is True
    assert (profile["lat"], profile["lng"]) == CITY_POINTS["Mumbai"]


async def test_C1_fresh_user_every_call(client) -> None:
    a = (await eval_token(client, diet="veg", city="Pune")).json()["token"]
    b = (await eval_token(client, diet="veg", city="Pune")).json()["token"]
    assert a != b
    assert (await me(client, a)).json()["id"] != (await me(client, b)).json()["id"]


async def test_C1_defaults_and_synonyms(client) -> None:
    token = (await eval_token(client, diet="nonveg", city=" bangalore ", allergens=["Nuts"])).json()
    profile = (await me(client, token["token"])).json()
    assert profile["city"] == "Bengaluru"
    assert profile["allergens"] == ["peanut", "tree_nut"]
    assert profile["default_budget"] == 500
    token = (await eval_token(client, diet="veg", city="Delhi", allergens=None)).json()
    assert (await me(client, token["token"])).json()["allergens"] == []


async def test_C1_unknown_allergen_is_422(client) -> None:
    response = await eval_token(client, diet="veg", city="Delhi", allergens=["dairy", "fish"])
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNKNOWN_ALLERGEN"


@pytest.mark.parametrize(
    "body",
    [
        {"diet": "vegan", "city": "Delhi"},
        {"diet": "veg"},
        {"diet": "veg", "city": "Delhi", "budget": 0},
        {"diet": "veg", "city": "Kolkata"},
    ],
)
async def test_C1_invalid_body_is_422(client, body) -> None:
    assert (await client.post("/api/eval/token", json=body)).status_code == 422


async def test_C1_extra_fields_are_ignored(client) -> None:
    response = await eval_token(client, diet="veg", city="Chennai", name="grader", user_id="x")
    assert response.status_code == 200


async def test_T8_eval_users_cannot_log_in_by_password(client) -> None:
    await eval_token(client, diet="veg", city="Chennai")
    with psycopg.connect(TEST_URL) as conn:
        email, pw_hash = conn.execute("SELECT email, pw_hash FROM users").fetchone()
    assert pw_hash is None
    response = await client.post("/api/auth/login", json={"email": email, "password": "x" * 8})
    assert response.status_code == 401


async def test_T8_rate_limited_at_30_a_minute(client, advance_clock) -> None:
    for _ in range(30):
        assert (await eval_token(client, diet="veg", city="Pune")).status_code == 200
    response = await eval_token(client, diet="veg", city="Pune")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    advance_clock(timedelta(seconds=61))
    assert (await eval_token(client, diet="veg", city="Pune")).status_code == 200


async def test_T6_eval_token_expires_after_24_hours(client, advance_clock) -> None:
    token = (await eval_token(client, diet="veg", city="Pune")).json()["token"]
    advance_clock(timedelta(hours=23, minutes=59))
    assert (await me(client, token)).status_code == 200
    advance_clock(timedelta(hours=24))
    assert (await me(client, token)).status_code == 401
