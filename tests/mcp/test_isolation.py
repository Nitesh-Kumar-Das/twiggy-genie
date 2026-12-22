import asyncio

from tests.mcp.conftest import error_code, new_token, ok


async def test_I5_mcp_interleaved_users_see_only_their_own_cart(client, mcp_client) -> None:
    token_a, token_b = await new_token(client), await new_token(client, diet="nonveg")
    async with mcp_client(token_a) as a, mcp_client(token_b) as b:

        async def add_and_view(mcp, dish):
            ok(await mcp.call_tool("add_to_cart", {"dish_id": dish}))
            return ok(await mcp.call_tool("view_cart"))

        calls = [add_and_view(a, "D0001") if i % 2 else add_and_view(b, "D0091") for i in range(20)]
        carts = await asyncio.gather(*calls)
        final_a = ok(await a.call_tool("view_cart"))
        final_b = ok(await b.call_tool("view_cart"))
    for i, cart in enumerate(carts):
        assert {line["dish_id"] for line in cart["lines"]} == ({"D0001"} if i % 2 else {"D0091"})
    assert [(x["dish_id"], x["quantity"]) for x in final_a["lines"]] == [("D0001", 10)]
    assert [(x["dish_id"], x["quantity"]) for x in final_b["lines"]] == [("D0091", 10)]


async def test_I5_mcp_cannot_track_another_users_order(client, mcp_client) -> None:
    owner = await new_token(client)
    async with mcp_client(owner) as mcp:
        ok(await mcp.call_tool("add_to_cart", {"dish_id": "D0001"}))
        preview = ok(await mcp.call_tool("preview_order"))
        order = ok(
            await mcp.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]})
        )
    async with mcp_client(await new_token(client)) as other:
        tracked = await other.call_tool("track_order", {"order_id": order["order_id"]})
        cancelled = await other.call_tool("cancel_order", {"order_id": order["order_id"]})
        latest = await other.call_tool("track_order")
    assert error_code(tracked) == "ORDER_NOT_FOUND"
    assert error_code(cancelled) == "ORDER_NOT_FOUND"
    assert error_code(latest) == "ORDER_NOT_FOUND"
