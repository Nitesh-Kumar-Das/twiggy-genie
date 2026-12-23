import asyncio

import psycopg
import pytest

from app.errors import DomainError
from app.models import EvalTokenIn
from app.repo import users
from app.services import auth_service, cart_service, order_service, profile_service
from tests.api.helpers import add_item, eval_headers
from tests.conftest import TEST_URL

ROUNDS = 20
BLOCKED_SECONDS = 0.3


async def ready(diet: str = "nonveg"):
    token = await auth_service.create_eval_user(EvalTokenIn(diet=diet, city="Bengaluru"))
    user = await auth_service.authenticate(token)
    await cart_service.add(user, "D0001", 1, False)
    preview = await order_service.preview(user)
    return token, user, str(preview.confirmation_id)


def pause_after(monkeypatch, module, name: str) -> tuple[asyncio.Event, asyncio.Event]:
    real = getattr(module, name)
    reached, release = asyncio.Event(), asyncio.Event()

    async def paused(*args):
        result = await real(*args)
        reached.set()
        await release.wait()
        return result

    monkeypatch.setattr(module, name, paused)
    return reached, release


async def is_blocked(task: asyncio.Task) -> bool:
    done, _ = await asyncio.wait({task}, timeout=BLOCKED_SECONDS)
    return not done


async def test_I2_place_preview_and_add_together_never_fail_or_order_twice(client) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    unexpected, placed = [], 0
    for _ in range(ROUNDS):
        await client.delete("/api/cart", headers=headers)
        assert (await add_item(client, headers, "D0001")).status_code == 200
        preview = await client.post("/api/orders/preview", headers=headers)
        order = {"confirmation_id": preview.json()["confirmation_id"]}
        results = await asyncio.gather(
            client.post("/api/orders", json=order, headers=headers),
            client.post("/api/orders/preview", headers=headers),
            add_item(client, headers, "D0003"),
            client.post("/api/orders", json=order, headers=headers),
            return_exceptions=True,
        )
        codes = [r if isinstance(r, Exception) else r.status_code for r in results]
        unexpected += [c for c in codes if c not in (200, 201, 409)]
        created = [codes[0], codes[3]].count(201)
        assert created <= 1
        placed += created
    assert unexpected == []
    with psycopg.connect(TEST_URL) as conn:
        orders, ids = conn.execute(
            "SELECT count(*), count(DISTINCT confirmation_id) FROM orders"
        ).fetchone()
    assert orders == ids == placed


async def test_I1_a_diet_change_during_place_waits_for_the_order(client, monkeypatch) -> None:
    token, user, confirmation_id = await ready()
    reached, release = pause_after(monkeypatch, users, "lock_restrictions")
    place = asyncio.create_task(order_service.place(user, confirmation_id, None))
    await asyncio.wait_for(reached.wait(), 5)
    monkeypatch.undo()
    tighten = asyncio.create_task(profile_service.tighten(user, "jain", None))
    blocked = await is_blocked(tighten)
    release.set()
    assert (await place).status == "PLACED"
    assert (await tighten).diet == "jain"
    assert blocked
    assert (await auth_service.authenticate(token)).diet == "jain"


async def test_I1_place_waits_for_an_unfinished_diet_change_and_obeys_it(
    client, monkeypatch
) -> None:
    _, user, confirmation_id = await ready()
    reached, release = pause_after(monkeypatch, users, "set_restrictions")
    tighten = asyncio.create_task(profile_service.tighten(user, "jain", None))
    await asyncio.wait_for(reached.wait(), 5)
    place = asyncio.create_task(order_service.place(user, confirmation_id, None))
    blocked = await is_blocked(place)
    release.set()
    await tighten
    with pytest.raises(DomainError) as err:
        await place
    assert err.value.code == "DIET_VIOLATION"
    assert blocked
    assert await order_service.recent(user) == []
