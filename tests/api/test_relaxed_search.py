import pytest


async def token(client, **profile):
    body = {"allergens": [], "budget": 500} | profile
    made = await client.post("/api/eval/token", json=body)
    return {"Authorization": f"Bearer {made.json()['token']}"}


async def search(client, headers, query):
    found = await client.get("/api/restaurants", params={"query": query}, headers=headers)
    return found.json()


@pytest.mark.parametrize(
    "query",
    [
        "chicken biryani for two",
        "chicken biryani for 2",
        "best chicken biryani",
        "chicken biryanis",
    ],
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


@pytest.mark.parametrize("query", ["best pizza under 300", "fries"])
async def test_a_dish_we_do_not_sell_still_finds_nothing(client, query):
    headers = await token(client, diet="veg", city="Bengaluru")
    assert (await search(client, headers, query))["results"] == []


@pytest.mark.parametrize(
    ("query", "same_as"),
    [
        ("dosa for 2", {"query": "dosa"}),
        ("2 masala dosa", {"query": "masala dosa"}),
        ("dosa under 300 for 4", {"query": "dosa", "max_price": 300}),
    ],
)
async def test_a_number_of_people_is_not_a_restaurant_number(client, query, same_as):
    headers = await token(client, diet="nonveg", city="Mumbai")
    exact = (await client.get("/api/restaurants", params=same_as, headers=headers)).json()
    assert exact["results"]
    assert await search(client, headers, query) == exact


async def test_a_restaurant_number_still_finds_that_restaurant(client):
    headers = await token(client, diet="nonveg", city="Mumbai")
    found = await search(client, headers, "Dosa Express 2")
    assert [r["name"] for r in found["results"]] == ["Dosa Express 2"]


async def test_brownies_finds_chocolate_brownie(client):
    headers = await token(client, diet="eggetarian", city="Bengaluru")
    found = await search(client, headers, "brownies")
    dishes = [d["name"] for r in found["results"] for d in r["top_dishes"]]
    assert dishes and all(name.startswith("Chocolate Brownie") for name in dishes)
