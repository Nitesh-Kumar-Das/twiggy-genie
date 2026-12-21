import asyncio
from datetime import datetime

import pytest

from app import clock
from app.config import settings
from app.core.hours import IST
from tests.api.helpers import add_item, eval_headers


async def blr_veg(client, **extra):
    return await eval_headers(client, diet="veg", city="Bengaluru", **extra)


async def test_C2_add_D0001_returns_cart_view(client) -> None:
    headers = await blr_veg(client)
    response = await add_item(client, headers, "D0001")
    assert response.status_code == 200
    cart = response.json()
    assert cart["restaurant_id"] == "R001"
    assert cart["lines"] == [
        {
            "dish_id": "D0001",
            "name": "Mysore Masala Dosa",
            "quantity": 1,
            "unit_price": 343,
            "line_total": 343,
        }
    ]
    assert cart["total"] == 343 and cart["eta_minutes"] >= 10
    assert cart["warnings"] == [] and cart["requires_amount_ack"] is False
    assert (await client.get("/api/cart", headers=headers)).json() == cart


async def test_A10_adding_again_increments_and_caps_at_20(client) -> None:
    headers = await blr_veg(client)
    await add_item(client, headers, "D0001", quantity=15)
    cart = (await add_item(client, headers, "D0001", quantity=10)).json()
    assert cart["lines"][0]["quantity"] == 20


@pytest.mark.parametrize("quantity", [0, 21, -1])
async def test_A10_quantity_out_of_range(client, quantity) -> None:
    response = await add_item(client, await blr_veg(client), "D0001", quantity=quantity)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "QUANTITY_INVALID"


async def test_unknown_dish(client) -> None:
    response = await add_item(client, await blr_veg(client), "D9999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DISH_NOT_FOUND"


@pytest.mark.parametrize(
    ("profile", "dish_id", "code"),
    [
        ({"diet": "veg", "allergens": ["peanut"]}, "D0156", "ALLERGEN_VIOLATION"),
        ({"diet": "veg"}, "D0091", "DIET_VIOLATION"),
        ({"diet": "jain"}, "D0001", "DIET_VIOLATION"),
        ({"diet": "nonveg"}, "D0301", "RESTAURANT_CLOSED"),
    ],
)
async def test_I1_I8_add_blocked_and_cart_unchanged(client, profile, dish_id, code) -> None:
    headers = await eval_headers(client, city="Bengaluru", **profile)
    response = await add_item(client, headers, dish_id)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"].startswith("BLOCKED:") and error["hint"]
    assert (await client.get("/api/cart", headers=headers)).json()["lines"] == []


async def test_A9_one_restaurant_per_cart(client) -> None:
    headers = await blr_veg(client)
    await add_item(client, headers, "D0001")
    response = await add_item(client, headers, "D1001")
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CART_RESTAURANT_MISMATCH"
    assert "Chaat Hub 1" in error["hint"] and "replace_cart=true" in error["hint"]
    cart = (await add_item(client, headers, "D1001", replace_cart=True)).json()
    assert cart["restaurant_id"] == "R041"
    assert [line["dish_id"] for line in cart["lines"]] == ["D1001"]


async def test_A5_cross_city_add_warns(client) -> None:
    headers = await eval_headers(client, diet="veg", city="Delhi")
    cart = (await add_item(client, headers, "D0001")).json()
    assert cart["restaurant_id"] == "R001"
    assert cart["warnings"][0].startswith("CROSS_CITY:")


async def test_update_remove_and_clear(client) -> None:
    headers = await blr_veg(client)
    await add_item(client, headers, "D0001")
    patch = await client.patch("/api/cart/items/D0001", json={"quantity": 3}, headers=headers)
    assert patch.json()["total"] == 3 * 343
    missing = await client.patch("/api/cart/items/D0002", json={"quantity": 1}, headers=headers)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_IN_CART"
    bad = await client.patch("/api/cart/items/D0001", json={"quantity": 21}, headers=headers)
    assert bad.json()["error"]["code"] == "QUANTITY_INVALID"
    empty = (
        await client.patch("/api/cart/items/D0001", json={"quantity": 0}, headers=headers)
    ).json()
    assert empty["lines"] == [] and empty["restaurant_id"] is None and empty["eta_minutes"] is None
    await add_item(client, headers, "D1001")
    cleared = (await client.delete("/api/cart", headers=headers)).json()
    assert cleared["lines"] == [] and cleared["total"] == 0


async def test_I3_high_value_cart_flags(client) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Hyderabad", budget=400)
    cart = (await add_item(client, headers, "D0091", quantity=10)).json()
    assert cart["total"] == 2280
    assert cart["requires_amount_ack"] is True and cart["over_budget"] is True


async def test_I5_carts_are_isolated(client) -> None:
    a, b = await blr_veg(client), await blr_veg(client)
    await add_item(client, a, "D0001")
    assert (await client.get("/api/cart", headers=b)).json()["lines"] == []
    assert (await client.get("/api/cart")).status_code == 401


async def test_A9_concurrent_adds_from_two_restaurants_keep_one(client) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Bengaluru")
    results = await asyncio.gather(
        *[add_item(client, headers, d) for d in ("D0001", "D1001", "D0002", "D1002")]
    )
    codes = sorted(r.status_code for r in results)
    cart = (await client.get("/api/cart", headers=headers)).json()
    restaurants = {line["dish_id"][:3] for line in cart["lines"]}
    assert len({cart["restaurant_id"]}) == 1 and cart["lines"]
    assert all(c in (200, 409) for c in codes)
    assert restaurants <= {"D00", "D10"} and len(restaurants) == 1


async def test_I8_add_outside_opening_hours_is_blocked(client, monkeypatch) -> None:
    monkeypatch.setattr(settings, "enforce_open_hours", True)
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 22, 3, 0, tzinfo=IST))
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    response = await add_item(client, headers, "D0001")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "RESTAURANT_CLOSED"
    assert (await client.get("/api/cart", headers=headers)).json()["lines"] == []
