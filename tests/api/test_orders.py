import asyncio
import uuid
from datetime import datetime, timedelta

import psycopg
import pytest

from app import clock
from app.config import settings
from app.core.hours import IST
from tests.api.helpers import add_item, eval_headers, signup_body
from tests.conftest import TEST_URL


async def preview(client, headers):
    return await client.post("/api/orders/preview", headers=headers)


async def place(client, headers, confirmation_id, **extra):
    body = {"confirmation_id": str(confirmation_id), **extra}
    return await client.post("/api/orders", json=body, headers=headers)


async def ready(client, dish="D0001", quantity=1, **profile):
    headers = await eval_headers(client, **({"diet": "veg", "city": "Bengaluru"} | profile))
    assert (await add_item(client, headers, dish, quantity=quantity)).status_code == 200
    body = (await preview(client, headers)).json()
    return headers, body


def code(response) -> str:
    return response.json()["error"]["code"]


async def test_I2_happy_path_place_then_track_to_delivered(client, advance_clock) -> None:
    headers, pv = await ready(client)
    assert pv["total"] == 343 and pv["lines"][0]["dish_id"] == "D0001"
    assert pv["next_step"].startswith("Show this preview to the user")
    response = await place(client, headers, pv["confirmation_id"])
    assert response.status_code == 201
    order = response.json()
    assert order["status"] == "PLACED" and order["total"] == 343
    assert order["delivery_address"] == pv["delivery_address"]
    assert (await client.get("/api/cart", headers=headers)).json()["lines"] == []
    tracked = (await client.get(f"/api/orders/{order['order_id']}", headers=headers)).json()
    assert tracked["status"] == "PLACED" and tracked["minutes_remaining"] > 0
    advance_clock(timedelta(hours=1))
    tracked = (await client.get(f"/api/orders/{order['order_id']}", headers=headers)).json()
    assert tracked["status"] == "DELIVERED" and tracked["minutes_remaining"] == 0
    assert [t["status"] for t in tracked["timeline"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]


async def test_I2_preview_on_empty_cart(client) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    response = await preview(client, headers)
    assert response.status_code == 409 and code(response) == "CART_EMPTY"


@pytest.mark.parametrize("bad_id", [uuid.uuid4(), "not-a-uuid"])
async def test_I2_unknown_confirmation_is_invalid(client, bad_id) -> None:
    headers, _ = await ready(client)
    assert code(await place(client, headers, bad_id)) == "CONFIRMATION_INVALID"


async def test_I2_I5_other_users_confirmation_is_invalid_not_a_different_code(client) -> None:
    _, pv = await ready(client)
    other, _ = await ready(client)
    assert code(await place(client, other, pv["confirmation_id"])) == "CONFIRMATION_INVALID"


async def test_I2_expired_after_5_minutes(client, advance_clock) -> None:
    headers, pv = await ready(client)
    advance_clock(timedelta(seconds=301))
    assert code(await place(client, headers, pv["confirmation_id"])) == "CONFIRMATION_EXPIRED"


async def test_I2_still_valid_at_299_seconds(client, advance_clock) -> None:
    headers, pv = await ready(client)
    advance_clock(timedelta(seconds=299))
    assert (await place(client, headers, pv["confirmation_id"])).status_code == 201


async def test_I2_expired_at_exactly_300_seconds(client, monkeypatch) -> None:
    start = datetime(2026, 12, 22, 12, 0, tzinfo=IST)
    now = {"t": start}
    monkeypatch.setattr(clock, "now", lambda: now["t"])
    headers, pv = await ready(client)
    now["t"] = start + timedelta(seconds=300)
    assert code(await place(client, headers, pv["confirmation_id"])) == "CONFIRMATION_EXPIRED"


async def test_I2_new_preview_keeps_older_id_valid(client) -> None:
    headers, first = await ready(client)
    assert (await preview(client, headers)).status_code == 200
    assert (await place(client, headers, first["confirmation_id"])).status_code == 201


async def test_I2_same_id_twice_is_used(client) -> None:
    headers, pv = await ready(client)
    assert (await place(client, headers, pv["confirmation_id"])).status_code == 201
    assert code(await place(client, headers, pv["confirmation_id"])) == "CONFIRMATION_USED"


async def test_I2_concurrent_double_place_makes_one_order(client) -> None:
    headers, pv = await ready(client)
    results = await asyncio.gather(
        *[place(client, headers, pv["confirmation_id"]) for _ in range(5)]
    )
    assert sorted(r.status_code for r in results) == [201, 409, 409, 409, 409]
    assert {code(r) for r in results if r.status_code == 409} == {"CONFIRMATION_USED"}
    with psycopg.connect(TEST_URL) as conn:
        (count,) = conn.execute("SELECT count(*) FROM orders").fetchone()
    assert count == 1


async def test_I2_cart_change_after_preview(client) -> None:
    headers, pv = await ready(client)
    await add_item(client, headers, "D0001")
    assert code(await place(client, headers, pv["confirmation_id"])) == "CART_CHANGED"
    pv = (await preview(client, headers)).json()
    await client.patch("/api/cart/items/D0001", json={"quantity": 5}, headers=headers)
    assert code(await place(client, headers, pv["confirmation_id"])) == "CART_CHANGED"


async def test_I4_address_change_after_preview(client) -> None:
    signup = await client.post("/api/auth/signup", json=signup_body(allergens=[]))
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}
    await add_item(client, headers, "D0001")
    pv = (await preview(client, headers)).json()
    profile = signup_body(allergens=[], lat=12.99, lng=77.6)
    del profile["email"], profile["password"]
    await client.put("/api/me", json=profile, headers=headers)
    assert code(await place(client, headers, pv["confirmation_id"])) == "CART_CHANGED"


async def test_I4_address_text_change_alone_after_preview(client) -> None:
    signup = await client.post("/api/auth/signup", json=signup_body(allergens=[]))
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}
    await add_item(client, headers, "D0001")
    pv = (await preview(client, headers)).json()
    profile = signup_body(allergens=[], address_text="42 New Street, Bengaluru")
    del profile["email"], profile["password"]
    await client.put("/api/me", json=profile, headers=headers)
    assert code(await place(client, headers, pv["confirmation_id"])) == "CART_CHANGED"


async def test_I3_amount_ack_over_2000(client) -> None:
    headers, pv = await ready(client, dish="D0091", quantity=10, diet="nonveg", city="Hyderabad")
    assert pv["total"] == 2280 and pv["requires_amount_ack"] is True
    missing = await place(client, headers, pv["confirmation_id"])
    assert code(missing) == "AMOUNT_ACK_REQUIRED"
    assert "acknowledge_total=2280" in missing.json()["error"]["hint"]
    wrong = await place(client, headers, pv["confirmation_id"], acknowledge_total=2279)
    assert code(wrong) == "AMOUNT_ACK_MISMATCH"
    ok = await place(client, headers, pv["confirmation_id"], acknowledge_total=2280)
    assert ok.status_code == 201 and ok.json()["total"] == 2280


async def test_I1_diet_tightened_after_add_blocks_preview(client) -> None:
    signup = await client.post("/api/auth/signup", json=signup_body(allergens=[]))
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}
    await add_item(client, headers, "D0001")
    profile = signup_body(diet="jain", allergens=[])
    del profile["email"], profile["password"]
    await client.put("/api/me", json=profile, headers=headers)
    response = await preview(client, headers)
    assert response.status_code == 422 and code(response) == "DIET_VIOLATION"


async def test_I1_allergen_added_after_preview_blocks_place(client) -> None:
    signup = await client.post("/api/auth/signup", json=signup_body(allergens=[]))
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}
    await add_item(client, headers, "D0156")
    pv = (await preview(client, headers)).json()
    profile = signup_body(allergens=["peanut"])
    del profile["email"], profile["password"]
    await client.put("/api/me", json=profile, headers=headers)
    response = await place(client, headers, pv["confirmation_id"])
    assert code(response) == "ALLERGEN_VIOLATION"
    with psycopg.connect(TEST_URL) as conn:
        assert conn.execute("SELECT count(*) FROM orders").fetchone() == (0,)


async def test_I5_track_errors(client) -> None:
    headers, pv = await ready(client)
    other = await eval_headers(client, diet="veg", city="Bengaluru")
    assert code(await client.get("/api/orders/not-a-uuid", headers=headers)) == "ORDER_NOT_FOUND"
    order_id = (await place(client, headers, pv["confirmation_id"])).json()["order_id"]
    response = await client.get(f"/api/orders/{order_id}", headers=other)
    assert response.status_code == 404 and code(response) == "ORDER_NOT_FOUND"
    assert (await client.get("/api/orders", headers=other)).json() == []
    listed = (await client.get("/api/orders", headers=headers)).json()
    assert [o["order_id"] for o in listed] == [order_id]


async def test_A7_cancel_only_while_placed_or_accepted(client, advance_clock) -> None:
    headers, pv = await ready(client)
    first = (await place(client, headers, pv["confirmation_id"])).json()["order_id"]
    response = await client.post(f"/api/orders/{first}/cancel", headers=headers)
    assert response.status_code == 200 and response.json()["status"] == "CANCELLED"
    again = await client.post(f"/api/orders/{first}/cancel", headers=headers)
    assert code(again) == "CANNOT_CANCEL" and "CANCELLED" in again.json()["error"]["message"]
    await add_item(client, headers, "D0001")
    pv = (await preview(client, headers)).json()
    second = (await place(client, headers, pv["confirmation_id"])).json()["order_id"]
    advance_clock(timedelta(seconds=13))
    late = await client.post(f"/api/orders/{second}/cancel", headers=headers)
    assert late.status_code == 409 and "PREPARING" in late.json()["error"]["message"]
    tracked = (await client.get(f"/api/orders/{first}", headers=headers)).json()
    assert tracked["status"] == "CANCELLED"


async def test_G2_usual_comes_from_placed_orders(client) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    assert (await client.get("/api/me/usual", headers=headers)).json() is None
    for _ in range(2):
        await add_item(client, headers, "D0001")
        pv = (await client.post("/api/orders/preview", headers=headers)).json()
        await client.post(
            "/api/orders", json={"confirmation_id": pv["confirmation_id"]}, headers=headers
        )
    usual = (await client.get("/api/me/usual", headers=headers)).json()
    assert (usual["restaurant_id"], usual["dish_id"]) == ("R001", "D0001")
    assert usual["restaurant_orders"] == 2


async def test_I8_restaurant_closing_after_add_blocks_preview_and_place(
    client, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "enforce_open_hours", True)
    now = {"t": datetime(2026, 12, 22, 22, 58, tzinfo=IST)}
    monkeypatch.setattr(clock, "now", lambda: now["t"])
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    assert (await add_item(client, headers, "D0001")).status_code == 200
    pv = (await client.post("/api/orders/preview", headers=headers)).json()
    now["t"] = datetime(2026, 12, 22, 23, 1, tzinfo=IST)
    preview = await client.post("/api/orders/preview", headers=headers)
    place = await client.post(
        "/api/orders", json={"confirmation_id": pv["confirmation_id"]}, headers=headers
    )
    for response in (preview, place):
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "RESTAURANT_CLOSED"


async def test_I5_cannot_cancel_another_users_order(client) -> None:
    headers, pv = await ready(client)
    order_id = (await place(client, headers, pv["confirmation_id"])).json()["order_id"]
    other = await eval_headers(client, diet="veg", city="Bengaluru")
    response = await client.post(f"/api/orders/{order_id}/cancel", headers=other)
    assert response.status_code == 404 and code(response) == "ORDER_NOT_FOUND"
    mine = (await client.get(f"/api/orders/{order_id}", headers=headers)).json()
    assert mine["status"] != "CANCELLED"


@pytest.mark.parametrize("extra", [{"address": "1 Evil St"}, {"user_id": str(uuid.uuid4())}])
async def test_I4_I5_ordering_requests_reject_address_and_user_id(client, extra) -> None:
    headers, pv = await ready(client)
    item = {"dish_id": "D0001", "quantity": 1, **extra}
    responses = [
        await client.post("/api/cart/items", json=item, headers=headers),
        await client.patch("/api/cart/items/D0001", json={"quantity": 2, **extra}, headers=headers),
        await place(client, headers, pv["confirmation_id"], **extra),
    ]
    assert [r.status_code for r in responses] == [422, 422, 422]
    assert (await client.get("/api/orders", headers=headers)).json() == []


async def test_I1_allergen_added_after_add_blocks_preview(client) -> None:
    signup = await client.post("/api/auth/signup", json=signup_body(allergens=[], diet="veg"))
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}
    assert (await add_item(client, headers, "D0156")).status_code == 200
    profile = signup_body(allergens=["peanut"], diet="veg")
    del profile["email"], profile["password"]
    assert (await client.put("/api/me", json=profile, headers=headers)).status_code == 200
    response = await preview(client, headers)
    assert response.status_code == 422 and code(response) == "ALLERGEN_VIOLATION"
