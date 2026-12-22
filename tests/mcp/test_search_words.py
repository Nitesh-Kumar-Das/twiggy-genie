from tests.mcp.conftest import new_token, ok


def dishes(found: dict) -> list[dict]:
    return [d for r in found["results"] for d in r["top_dishes"]]


async def test_B1_teekha_in_the_query_means_spice_3_or_more(client, mcp_client) -> None:
    async with mcp_client(await new_token(client, diet="veg", city="Delhi")) as mcp:
        found = ok(await mcp.call_tool("search_restaurants", {"query": "teekha paneer"}))
    assert dishes(found)
    assert all(d["spice_level"] >= 3 and "paneer" in d["name"].lower() for d in dishes(found))


async def test_B1_kam_teekha_means_below_spice_3(client, mcp_client) -> None:
    async with mcp_client(await new_token(client, diet="veg", city="Delhi")) as mcp:
        found = ok(await mcp.call_tool("search_restaurants", {"query": "kam teekha paneer"}))
    assert dishes(found) and all(d["spice_level"] <= 2 for d in dishes(found))


async def test_B1_a_number_word_does_not_hide_the_dish(client, mcp_client) -> None:
    async with mcp_client(await new_token(client, diet="veg", city="Bengaluru")) as mcp:
        found = ok(await mcp.call_tool("search_restaurants", {"query": "teen masala dosa"}))
    assert dishes(found) and all("dosa" in d["name"].lower() for d in dishes(found))
