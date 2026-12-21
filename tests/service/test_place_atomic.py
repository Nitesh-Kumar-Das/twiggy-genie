import pytest

from app.models import EvalTokenIn
from app.repo import carts
from app.services import auth_service, cart_service, order_service


async def test_I2_failure_after_order_insert_rolls_everything_back(client, monkeypatch) -> None:
    token = await auth_service.create_eval_user(EvalTokenIn(diet="veg", city="Bengaluru"))
    user = await auth_service.authenticate(token)
    await cart_service.add(user, "D0001", 1, False)
    preview = await order_service.preview(user)

    async def broken_clear(*_args) -> None:
        raise RuntimeError("simulated failure after the order insert")

    real_clear = carts.clear_items
    monkeypatch.setattr(carts, "clear_items", broken_clear)
    with pytest.raises(RuntimeError):
        await order_service.place(user, str(preview.confirmation_id), None)
    monkeypatch.setattr(carts, "clear_items", real_clear)

    assert await order_service.recent(user) == []
    assert [line.dish_id for line in (await cart_service.view(user)).lines] == ["D0001"]
    placed = await order_service.place(user, str(preview.confirmation_id), None)
    assert placed.status == "PLACED"
