import asyncio

import pytest

from app.errors import DomainError
from app.models import EvalTokenIn
from app.services import auth_service, cart_service, order_service, profile_service


async def eval_user(diet: str, allergens: list[str] | None = None):
    token = await auth_service.create_eval_user(
        EvalTokenIn(diet=diet, allergens=allergens, city="Bengaluru")
    )
    return await auth_service.authenticate(token)


async def test_I7_tighten_diet_is_saved(client) -> None:
    token = await auth_service.create_eval_user(EvalTokenIn(diet="veg", city="Bengaluru"))
    user = await auth_service.authenticate(token)
    assert (await profile_service.tighten(user, "jain", None)).diet == "jain"
    assert (await auth_service.authenticate(token)).diet == "jain"


@pytest.mark.parametrize(
    ("current", "looser"), [("veg", "nonveg"), ("jain", "veg"), ("eggetarian", "nonveg")]
)
async def test_I7_cannot_loosen(client, current, looser) -> None:
    user = await eval_user(current)
    with pytest.raises(DomainError) as err:
        await profile_service.tighten(user, looser, None)
    assert err.value.code == "CANNOT_LOOSEN"


async def test_I7_same_diet_is_a_no_op(client) -> None:
    user = await eval_user("veg", ["soy"])
    assert (await profile_service.tighten(user, "veg", None)).diet == "veg"


async def test_I7_allergens_union_only_with_synonyms(client) -> None:
    user = await eval_user("veg", ["soy", "dairy"])
    tightened = await profile_service.tighten(user, None, ["kaju"])
    assert tightened.allergens == ["dairy", "soy", "tree_nut"]
    kept = await profile_service.tighten(tightened, None, ["soy"])
    assert kept.allergens == ["dairy", "soy", "tree_nut"]
    with pytest.raises(DomainError) as err:
        await profile_service.tighten(kept, None, ["fish"])
    assert err.value.code == "UNKNOWN_ALLERGEN"


async def test_I1_I7_tightened_profile_blocks_preview(client) -> None:
    user = await eval_user("veg")
    await cart_service.add(user, "D0001", 1, False)
    user = await profile_service.tighten(user, "jain", None)
    with pytest.raises(DomainError) as err:
        await order_service.preview(user)
    assert err.value.code == "DIET_VIOLATION"


async def test_I7_parallel_tightens_keep_every_allergen(client) -> None:
    token = await auth_service.create_eval_user(EvalTokenIn(diet="veg", city="Bengaluru"))
    user = await auth_service.authenticate(token)
    await asyncio.gather(
        profile_service.tighten(user, None, ["peanut"]),
        profile_service.tighten(user, None, ["soy"]),
        profile_service.tighten(user, "jain", None),
    )
    final = await auth_service.authenticate(token)
    assert (final.diet, final.allergens) == ("jain", ["peanut", "soy"])


async def test_I1_place_rechecks_the_stored_profile_not_the_request_snapshot(client) -> None:
    token = await auth_service.create_eval_user(EvalTokenIn(diet="nonveg", city="Bengaluru"))
    stale = await auth_service.authenticate(token)
    await cart_service.add(stale, "D0001", 1, False)
    preview = await order_service.preview(stale)
    await profile_service.tighten(stale, "jain", None)
    with pytest.raises(DomainError) as err:
        await order_service.place(stale, str(preview.confirmation_id), None)
    assert err.value.code == "DIET_VIOLATION"
