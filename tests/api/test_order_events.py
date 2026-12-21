import asyncio
import json
from datetime import timedelta

import pytest

from app.api import orders as orders_api
from tests.api.helpers import add_item, eval_headers


@pytest.fixture(autouse=True)
def fast_poll(monkeypatch) -> None:
    monkeypatch.setattr(orders_api, "POLL_SECONDS", 0.01)


async def placed_order(client):
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    await add_item(client, headers, "D0001")
    pv = (await client.post("/api/orders/preview", headers=headers)).json()
    order = await client.post(
        "/api/orders", json={"confirmation_id": pv["confirmation_id"]}, headers=headers
    )
    return headers, order.json()["order_id"]


def parse_events(body: str) -> list[dict]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "data" in fields:
            events.append({"event": fields.get("event"), **json.loads(fields["data"])})
    return events


async def test_G3_streams_status_changes_then_closes(client, advance_clock) -> None:
    headers, order_id = await placed_order(client)

    async def deliver_later() -> None:
        await asyncio.sleep(0.3)
        advance_clock(timedelta(hours=1))

    later = asyncio.create_task(deliver_later())
    response = await asyncio.wait_for(
        client.get(f"/api/orders/{order_id}/events", headers=headers), timeout=10
    )
    await later
    events = parse_events(response.text)
    assert [e["status"] for e in events] == ["PLACED", "DELIVERED"]
    assert all(e["event"] == "status" for e in events)
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"


async def test_G3_cancelled_order_sends_one_event(client) -> None:
    headers, order_id = await placed_order(client)
    await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    response = await asyncio.wait_for(
        client.get(f"/api/orders/{order_id}/events", headers=headers), timeout=10
    )
    assert [e["status"] for e in parse_events(response.text)] == ["CANCELLED"]


async def test_I5_other_users_order_is_404_before_streaming(client) -> None:
    _, order_id = await placed_order(client)
    other = await eval_headers(client, diet="veg", city="Bengaluru")
    response = await client.get(f"/api/orders/{order_id}/events", headers=other)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"


async def test_SEC_stream_ends_when_token_is_revoked(client) -> None:
    headers, order_id = await placed_order(client)

    async def logout_later() -> None:
        await asyncio.sleep(0.3)
        await client.post("/api/auth/logout", headers=headers)

    later = asyncio.create_task(logout_later())
    response = await asyncio.wait_for(
        client.get(f"/api/orders/{order_id}/events", headers=headers), timeout=10
    )
    await later
    events = parse_events(response.text)
    assert [e["event"] for e in events] == ["status", "error"]
    assert events[0]["status"] == "PLACED" and events[1]["code"] == "UNAUTHORIZED"
