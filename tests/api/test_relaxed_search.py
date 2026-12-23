import pytest


async def token(client, **profile):
    body = {"allergens": [], "budget": 500} | profile
    made = await client.post("/api/eval/token", json=body)
    return {"Authorization": f"Bearer {made.json()['token']}"}


async def search(client, headers, query):
    found = await client.get("/api/restaurants", params={"query": query}, headers=headers)
    return found.json()


@pytest.mark.parametrize(
    "query", ["chicken biryani for two", "best chicken biryani", "chicken biryanis"]
)
async def test_everyday_wording_finds_the_same_dish(client, query):
    headers = await token(client, diet="nonveg", city="Hyderabad")
    exact = await search(client, headers, "chicken biryani")
    assert exact["results"]
    assert await search(client, headers, query) == exact


async def test_everyday_wording_still_explains_blocked_dishes(client):
    headers = await token(client, diet="nonveg", allergens=["shellfish"], city="Chennai")
    found = await search(client, headers, "prawns")
    assert found["results"] == []
    assert found["hidden_matches"][0]["reason"] == "contains shellfish"


async def test_jain_food_returns_only_jain_dishes(client):
    headers = await token(client, diet="veg", city="Mumbai")
    found = await search(client, headers, "jain food")
    dishes = [d for r in found["results"] for d in r["top_dishes"]]
    assert dishes and all(d["jain_friendly"] for d in dishes)


async def test_a_dish_we_do_not_sell_still_finds_nothing(client):
    headers = await token(client, diet="veg", city="Bengaluru")
    assert (await search(client, headers, "best pizza under 300"))["results"] == []
