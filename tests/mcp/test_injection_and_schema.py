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


async def test_I4_mcp_place_order_has_no_address_field(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
    for name in ("add_to_cart", "preview_order", "place_order"):
        fields = tools[name].input_schema.get("properties", {})
        assert not [f for f in fields if any(w in f for w in ADDRESS_WORDS)], name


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
    assert all("allowed_for_you" in d for d in menu["dishes"])
    assert error_code(missing) == "RESTAURANT_NOT_FOUND"
