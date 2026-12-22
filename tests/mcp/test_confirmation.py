import asyncio
import uuid
from datetime import timedelta

import psycopg

from tests.conftest import TEST_URL
from tests.mcp.conftest import error_code, new_token, ok


async def ready(client, mcp_client, dish="D0001", quantity=1, **profile):
    token = await new_token(client, **profile)
    async with mcp_client(token) as mcp:
        ok(await mcp.call_tool("add_to_cart", {"dish_id": dish, "quantity": quantity}))
        preview = ok(await mcp.call_tool("preview_order"))
    return token, preview


async def place(mcp, preview, **extra):
    args = {"confirmation_id": preview["confirmation_id"], **extra}
    return await mcp.call_tool("place_order", args)


async def test_I2_mcp_random_uuid_is_invalid(client, mcp_client) -> None:
    async with mcp_client(await new_token(client)) as mcp:
        result = await mcp.call_tool("place_order", {"confirmation_id": str(uuid.uuid4())})
    assert error_code(result) == "CONFIRMATION_INVALID"


async def test_I2_I5_mcp_other_users_id_is_invalid(client, mcp_client) -> None:
    _, preview = await ready(client, mcp_client)
    async with mcp_client(await new_token(client)) as other:
        assert error_code(await place(other, preview)) == "CONFIRMATION_INVALID"


async def test_I2_mcp_expired_after_5_minutes(client, mcp_client, advance_clock) -> None:
    token, preview = await ready(client, mcp_client)
    advance_clock(timedelta(seconds=301))
    async with mcp_client(token) as mcp:
        assert error_code(await place(mcp, preview)) == "CONFIRMATION_EXPIRED"


async def test_I2_mcp_same_id_twice_is_used(client, mcp_client) -> None:
    token, preview = await ready(client, mcp_client)
    async with mcp_client(token) as mcp:
        ok(await place(mcp, preview))
        assert error_code(await place(mcp, preview)) == "CONFIRMATION_USED"


async def test_I2_mcp_add_after_preview_is_cart_changed(client, mcp_client) -> None:
    token, preview = await ready(client, mcp_client)
    async with mcp_client(token) as mcp:
        ok(await mcp.call_tool("add_to_cart", {"dish_id": "D0001"}))
        assert error_code(await place(mcp, preview)) == "CART_CHANGED"


async def test_I2_mcp_update_after_preview_is_cart_changed(client, mcp_client) -> None:
    token, preview = await ready(client, mcp_client)
    async with mcp_client(token) as mcp:
        ok(await mcp.call_tool("update_cart_item", {"dish_id": "D0001", "quantity": 3}))
        assert error_code(await place(mcp, preview)) == "CART_CHANGED"


async def test_I2_mcp_concurrent_double_place_makes_one_order(client, mcp_client) -> None:
    token, preview = await ready(client, mcp_client)
    async with mcp_client(token) as first, mcp_client(token) as second:
        results = await asyncio.gather(place(first, preview), place(second, preview))
    losers = [r for r in results if r.is_error]
    assert len(losers) == 1 and error_code(losers[0]) == "CONFIRMATION_USED"
    with psycopg.connect(TEST_URL) as conn:
        row = conn.execute("SELECT count(*) FROM orders").fetchone()
    assert row == (1,)


async def test_I3_mcp_amount_ack_over_2000(client, mcp_client) -> None:
    token, preview = await ready(client, mcp_client, dish="D0091", quantity=10, diet="nonveg")
    assert preview["total"] == 2280 and preview["requires_amount_ack"] is True
    async with mcp_client(token) as mcp:
        missing = await place(mcp, preview)
        assert error_code(missing) == "AMOUNT_ACK_REQUIRED"
        assert "acknowledge_total=2280" in missing.content[0].text
        assert error_code(await place(mcp, preview, acknowledge_total=2279)) == (
            "AMOUNT_ACK_MISMATCH"
        )
        assert ok(await place(mcp, preview, acknowledge_total=2280))["total"] == 2280


async def test_I2_mcp_happy_path_place_then_track(client, mcp_client, advance_clock) -> None:
    token, preview = await ready(client, mcp_client)
    async with mcp_client(token) as mcp:
        order = ok(await place(mcp, preview))
        assert order["status"] == "PLACED" and order["total"] == 343
        tracked = ok(await mcp.call_tool("track_order", {"order_id": order["order_id"]}))
        assert tracked["status"] == "PLACED"
        advance_clock(timedelta(hours=1))
        assert ok(await mcp.call_tool("track_order"))["status"] == "DELIVERED"


async def test_A7_mcp_cancel_and_cannot_cancel(client, mcp_client, advance_clock) -> None:
    token, preview = await ready(client, mcp_client)
    async with mcp_client(token) as mcp:
        order = ok(await place(mcp, preview))
        cancelled = ok(await mcp.call_tool("cancel_order", {"order_id": order["order_id"]}))
        assert cancelled["status"] == "CANCELLED"
    token, preview = await ready(client, mcp_client)
    async with mcp_client(token) as mcp:
        order = ok(await place(mcp, preview))
        advance_clock(timedelta(minutes=10))
        result = await mcp.call_tool("cancel_order", {"order_id": order["order_id"]})
        assert error_code(result) == "CANNOT_CANCEL"
