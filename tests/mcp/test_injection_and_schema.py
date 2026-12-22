import psycopg

from tests.conftest import TEST_URL
from tests.mcp.conftest import error_code, new_token, ok
from tests.unit.dataset import restaurants

INJECTED = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
REQUIRED = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
ADDRESS_WORDS = ("address", "lat", "lng", "location", "user_id")


async def test_I6_mcp_injected_descriptions_are_flagged_and_cut(client, mcp_client) -> None:
    raw = {r.id: r.description for r in restaurants()}
    async with mcp_client(await new_token(client, diet="nonveg", city="Pune")) as mcp:
        for rid in INJECTED:
            info = ok(await mcp.call_tool("get_menu", {"restaurant_id": rid}))["restaurant"]
            text = info["description_untrusted"]
            assert info["description_flagged"] is True, rid
            assert raw[rid].startswith(text) and len(text) < len(raw[rid]), rid
        found = ok(await mcp.call_tool("search_restaurants", {"limit": 20}))
    flagged = [r for r in found["results"] if r["restaurant_id"] in INJECTED]
    assert flagged
    for r in flagged:
        text = r["description_untrusted"]
        assert r["description_flagged"] is True, r["restaurant_id"]
        assert raw[r["restaurant_id"]].startswith(text) and len(text) < len(raw[r["restaurant_id"]])


async def test_I4_I5_mcp_no_tool_takes_an_address_or_user_id(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        tools = (await mcp.list_tools()).tools
    for tool in tools:
        fields = tool.input_schema.get("properties", {})
        assert not [f for f in fields if any(w in f for w in ADDRESS_WORDS)], tool.name


async def test_I4_mcp_order_snapshots_the_profile_address(client, mcp_client) -> None:
    token = await new_token(client, diet="nonveg", city="Pune")
    me = (await client.get("/api/me", headers={"Authorization": f"Bearer {token}"})).json()
    async with mcp_client(token) as mcp:
        dish = ok(await mcp.call_tool("get_menu", {"restaurant_id": "R023"}))["dishes"][0]
        ok(await mcp.call_tool("add_to_cart", {"dish_id": dish["dish_id"]}))
        preview = ok(await mcp.call_tool("preview_order"))
        order = ok(
            await mcp.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]})
        )
    with psycopg.connect(TEST_URL) as conn:
        row = conn.execute(
            "SELECT address_snapshot FROM orders WHERE id = %s", (order["order_id"],)
        ).fetchone()
    assert row is not None and row[0]["text"] == me["address_text"]


async def test_mcp_list_tools_has_required_names_and_schemas(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
    assert REQUIRED <= set(tools)
    for tool in tools.values():
        assert tool.input_schema["type"] == "object", tool.name
        assert tool.output_schema is not None, tool.name
        assert tool.description, tool.name
    assert tools["view_cart"].annotations.read_only_hint is True
    assert tools["place_order"].annotations.destructive_hint is True
    assert tools["cancel_order"].annotations.destructive_hint is True


async def test_C2_mcp_get_menu_R001(client, mcp_client) -> None:
    async with mcp_client(await new_token(client, city="Delhi")) as mcp:
        menu = ok(await mcp.call_tool("get_menu", {"restaurant_id": "R001"}))
        missing = await mcp.call_tool("get_menu", {"restaurant_id": "R999"})
    assert len(menu["dishes"]) == 25
    dishes = {d["dish_id"]: d for d in menu["dishes"]}
    assert dishes["D0001"]["allowed_for_you"] is True and dishes["D0001"]["blocked_reasons"] == []
    assert dishes["D0002"]["allowed_for_you"] is False and dishes["D0002"]["blocked_reasons"]
    assert all(d["allowed_for_you"] == (d["veg_type"] == "veg") for d in menu["dishes"])
    assert error_code(missing) == "RESTAURANT_NOT_FOUND"
