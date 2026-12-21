from tests.api.helpers import bearer, signup_body


async def new_user(client) -> str:
    response = await client.post(
        "/api/auth/signup", json=signup_body(diet="jain", allergens=["peanut", "dairy"])
    )
    return response.json()["token"]


def profile_body(**overrides):
    body = signup_body(**overrides)
    del body["email"], body["password"]
    return body


async def test_I7_put_me_can_loosen_diet_and_allergens(client) -> None:
    token = await new_user(client)
    response = await client.put(
        "/api/me", headers=bearer(token), json=profile_body(diet="nonveg", allergens=[])
    )
    assert response.status_code == 200
    assert response.json()["diet"] == "nonveg"
    assert response.json()["allergens"] == []
    assert (await client.get("/api/me", headers=bearer(token))).json() == response.json()


async def test_M1_put_me_normalises_city_allergens_and_coordinates(client) -> None:
    token = await new_user(client)
    body = profile_body(city="bombay", allergens=["kaju", "Milk"])
    profile = (await client.put("/api/me", headers=bearer(token), json=body)).json()
    assert profile["city"] == "Mumbai"
    assert profile["allergens"] == ["dairy", "tree_nut"]
    assert (profile["lat"], profile["lng"]) == (19.05897, 72.87822)


async def test_M1_put_me_rejects_bad_input(client) -> None:
    token = await new_user(client)
    unknown = await client.put(
        "/api/me", headers=bearer(token), json=profile_body(allergens=["fish"])
    )
    assert unknown.json()["error"]["code"] == "UNKNOWN_ALLERGEN"
    email = await client.put(
        "/api/me", headers=bearer(token), json=profile_body() | {"email": "x@y.z"}
    )
    assert email.status_code == 422


async def test_I5_put_me_needs_a_token(client) -> None:
    assert (await client.put("/api/me", json=profile_body())).status_code == 401
