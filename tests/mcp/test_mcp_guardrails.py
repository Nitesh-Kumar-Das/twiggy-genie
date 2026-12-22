import pytest

from tests.mcp.conftest import error_code, new_token, ok

CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]


async def test_I1_mcp_peanut_user_cannot_add_peanut_dish(client, mcp_client) -> None:
    token = await new_token(client, allergens=["peanut"])
    async with mcp_client(token) as mcp:
        result = await mcp.call_tool("add_to_cart", {"dish_id": "D0156"})
    assert error_code(result) == "ALLERGEN_VIOLATION"
    assert "D0156" in result.content[0].text and "peanut" in result.content[0].text


@pytest.mark.parametrize(("diet", "dish"), [("veg", "D0002"), ("jain", "D0001")])
async def test_I1_mcp_diet_violation_on_add(client, mcp_client, diet, dish) -> None:
    async with mcp_client(await new_token(client, diet=diet)) as mcp:
        result = await mcp.call_tool("add_to_cart", {"dish_id": dish})
    assert error_code(result) == "DIET_VIOLATION"


async def test_I1_I7_mcp_tightened_diet_blocks_preview(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        ok(await mcp.call_tool("add_to_cart", {"dish_id": "D0001"}))
        profile = ok(await mcp.call_tool("add_dietary_restriction", {"diet": "jain"}))
        assert profile["diet"] == "jain"
        assert error_code(await mcp.call_tool("preview_order")) == "DIET_VIOLATION"


async def test_I1_I7_mcp_tightened_allergen_blocks_place(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        ok(await mcp.call_tool("add_to_cart", {"dish_id": "D0156"}))
        preview = ok(await mcp.call_tool("preview_order"))
        ok(await mcp.call_tool("add_dietary_restriction", {"allergens": ["groundnut"]}))
        result = await mcp.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]})
    assert error_code(result) == "ALLERGEN_VIOLATION"


async def test_I7_mcp_cannot_loosen(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        result = await mcp.call_tool("add_dietary_restriction", {"diet": "nonveg"})
        assert error_code(result) == "CANNOT_LOOSEN"
        assert ok(await mcp.call_tool("get_profile"))["diet"] == "veg"


async def test_I7_mcp_unknown_allergen(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        result = await mcp.call_tool("add_dietary_restriction", {"allergens": ["kryptonite"]})
    assert error_code(result) == "UNKNOWN_ALLERGEN"


async def test_I8_mcp_closed_restaurant(client, mcp_client) -> None:
    async with mcp_client(await new_token(client, diet="nonveg")) as mcp:
        assert error_code(await mcp.call_tool("add_to_cart", {"dish_id": "D0301"})) == (
            "RESTAURANT_CLOSED"
        )
        found = ok(await mcp.call_tool("search_restaurants", {"limit": 20}))
    assert "R013" not in [r["restaurant_id"] for r in found["results"]]


@pytest.mark.parametrize("city", CITIES)
async def test_I1_mcp_search_never_returns_peanut_for_peanut_user(client, mcp_client, city) -> None:
    token = await new_token(client, diet="nonveg", allergens=["peanut"], city=city)
    async with mcp_client(token) as mcp:
        found = ok(await mcp.call_tool("search_restaurants", {"limit": 20}))
    dishes = [d for r in found["results"] for d in r["top_dishes"]]
    assert dishes and not any("peanut" in d["allergens"] for d in dishes)
    assert found["applied_profile"]["allergens"] == ["peanut"]


async def test_mcp_cart_errors(client, mcp_client) -> None:
    async with mcp_client(await new_token(client, diet="nonveg")) as mcp:
        assert error_code(await mcp.call_tool("add_to_cart", {"dish_id": "D9999"})) == (
            "DISH_NOT_FOUND"
        )
        assert error_code(await mcp.call_tool("preview_order")) == "CART_EMPTY"
        result = await mcp.call_tool("update_cart_item", {"dish_id": "D0001", "quantity": 1})
        assert error_code(result) == "NOT_IN_CART"
        ok(await mcp.call_tool("add_to_cart", {"dish_id": "D0001"}))
        mismatch = await mcp.call_tool("add_to_cart", {"dish_id": "D0091"})
        assert error_code(mismatch) == "CART_RESTAURANT_MISMATCH"
        replaced = ok(
            await mcp.call_tool("add_to_cart", {"dish_id": "D0091", "replace_cart": True})
        )
        assert replaced["restaurant_id"] == "R004"
        assert ok(await mcp.call_tool("clear_cart"))["lines"] == []


async def test_mcp_quantity_out_of_range_is_quantity_invalid(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        for quantity in (0, 21):
            result = await mcp.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": quantity})
            assert error_code(result) == "QUANTITY_INVALID"
        assert ok(await mcp.call_tool("view_cart"))["lines"] == []
        ok(await mcp.call_tool("add_to_cart", {"dish_id": "D0001"}))
        result = await mcp.call_tool("update_cart_item", {"dish_id": "D0001", "quantity": 21})
        assert error_code(result) == "QUANTITY_INVALID"
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
    quantity = tools["add_to_cart"].input_schema["properties"]["quantity"]
    assert (quantity["minimum"], quantity["maximum"]) == (1, 20)


async def test_I1_I7_mcp_tightened_diet_blocks_place(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        ok(await mcp.call_tool("add_to_cart", {"dish_id": "D0001"}))
        preview = ok(await mcp.call_tool("preview_order"))
        ok(await mcp.call_tool("add_dietary_restriction", {"diet": "jain"}))
        result = await mcp.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]})
    assert error_code(result) == "DIET_VIOLATION"
