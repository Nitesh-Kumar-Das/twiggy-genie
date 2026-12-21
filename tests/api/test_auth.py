from datetime import timedelta

import psycopg
import pytest

from app.core.eta import CITY_POINTS
from tests.api.helpers import bearer, me, signup_body
from tests.conftest import TEST_URL


async def signup(client, **overrides):
    return await client.post("/api/auth/signup", json=signup_body(**overrides))


async def test_M1_signup_returns_a_working_token(client) -> None:
    response = await signup(client)
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "asha@example.com"
    assert body["user"]["is_eval"] is False
    assert (body["user"]["lat"], body["user"]["lng"]) == CITY_POINTS["Bengaluru"]
    assert (await me(client, body["token"])).json() == body["user"]


async def test_M1_signup_keeps_given_coordinates(client) -> None:
    user = (await signup(client, lat=12.9, lng=77.6)).json()["user"]
    assert (user["lat"], user["lng"]) == (12.9, 77.6)


async def test_M1_duplicate_email_any_case(client) -> None:
    await signup(client)
    response = await signup(client, email="ASHA@example.com")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "short"},
        {"email": "not-an-email"},
        {"is_eval": True},
        {"user_id": "00000000-0000-0000-0000-000000000000"},
        {"lat": 12.9},
        {"diet": "vegan"},
    ],
)
async def test_M1_signup_validation(client, overrides) -> None:
    assert (await signup(client, **overrides)).status_code == 422


async def test_M1_login_and_logout(client) -> None:
    await signup(client)
    response = await client.post(
        "/api/auth/login", json={"email": "Asha@Example.com", "password": "correct horse"}
    )
    assert response.status_code == 200
    token = response.json()["token"]
    assert (await me(client, token)).status_code == 200
    assert (await client.post("/api/auth/logout", headers=bearer(token))).status_code == 204
    assert (await me(client, token)).status_code == 401


async def test_T7_wrong_password_same_as_unknown_email(client) -> None:
    await signup(client)
    wrong = await client.post(
        "/api/auth/login", json={"email": "asha@example.com", "password": "wrong horse"}
    )
    unknown = await client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "wrong horse"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_T7_login_rate_limited_at_10_a_minute(client) -> None:
    body = {"email": "nobody@example.com", "password": "wrong horse"}
    for _ in range(10):
        assert (await client.post("/api/auth/login", json=body)).status_code == 401
    assert (await client.post("/api/auth/login", json=body)).status_code == 429


async def test_T6_T7_secrets_stored_hashed(client) -> None:
    token = (await signup(client)).json()["token"]
    with psycopg.connect(TEST_URL) as conn:
        (pw_hash,) = conn.execute("SELECT pw_hash FROM users").fetchone()
        hashes = [r[0] for r in conn.execute("SELECT token_hash FROM api_tokens")]
    assert pw_hash.startswith("$argon2id$")
    assert token not in hashes
    assert len(hashes) == 1 and len(hashes[0]) == 64


async def test_T6_token_expires_after_7_days(client, advance_clock) -> None:
    token = (await signup(client)).json()["token"]
    advance_clock(timedelta(days=6, hours=23))
    assert (await me(client, token)).status_code == 200
    advance_clock(timedelta(days=7))
    assert (await me(client, token)).status_code == 401


@pytest.mark.parametrize("headers", [{}, bearer("made-up"), {"Authorization": "Basic abc"}])
async def test_I5_missing_or_bad_token_is_401(client, headers) -> None:
    response = await client.get("/api/me", headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
