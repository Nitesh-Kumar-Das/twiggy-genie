from datetime import datetime

from psycopg import AsyncConnection

from app import clock, db
from app.config import settings
from app.core.eta import cart_eta, travel_minutes
from app.core.guardrails import HIGH_VALUE_THRESHOLD, Violation, check_dish
from app.errors import HINTS, DomainError
from app.models import CartLine, CartView, Dish, Profile, Restaurant
from app.repo import carts, catalog, conversations

MAX_QUANTITY = 20


def hours_check_time() -> datetime | None:
    return clock.now() if settings.enforce_open_hours else None


def raise_violations(violations: list[Violation], total: int | None = None) -> None:
    if violations:
        code = violations[0].code
        message = " ".join(v.message for v in violations)
        raise DomainError(code, message, HINTS[code].format(total=total))


def _check_quantity(quantity: int, allow_zero: bool) -> None:
    minimum = 0 if allow_zero else 1
    if not minimum <= quantity <= MAX_QUANTITY:
        raise DomainError("QUANTITY_INVALID", f"Quantity {quantity} is out of range.")


def build_view(
    user: Profile, restaurant: Restaurant | None, lines: list[tuple[Dish, int]]
) -> CartView:
    cart_lines = [
        CartLine(dish_id=d.id, name=d.name, quantity=q, unit_price=d.price, line_total=d.price * q)
        for d, q in lines
    ]
    total = sum(line.line_total for line in cart_lines)
    eta, warnings = None, []
    if restaurant is not None and lines:
        travel = travel_minutes((restaurant.lat, restaurant.lng), (user.lat, user.lng))
        eta = cart_eta((d.prep_minutes for d, _ in lines), travel)
        if restaurant.city != user.city:
            warnings.append(
                f"CROSS_CITY: {restaurant.name} is in {restaurant.city} but the delivery address "
                f"is in {user.city}; delivery takes about {eta} minutes."
            )
    listed = restaurant if lines else None
    return CartView(
        restaurant_id=listed.id if listed else None,
        restaurant_name=listed.name if listed else None,
        lines=cart_lines,
        total=total,
        eta_minutes=eta,
        over_budget=total > user.default_budget,
        requires_amount_ack=total > HIGH_VALUE_THRESHOLD,
        warnings=warnings,
    )


async def _view(conn: AsyncConnection, user: Profile) -> CartView:
    restaurant, lines = await carts.contents(conn, user.id)
    return build_view(user, restaurant, lines)


async def view(user: Profile) -> CartView:
    async with db.connection() as conn:
        return await _view(conn, user)


async def add(user: Profile, dish_id: str, quantity: int, replace_cart: bool) -> CartView:
    _check_quantity(quantity, allow_zero=False)
    async with db.connection() as conn:
        found = await catalog.dish_with_restaurant(conn, dish_id)
        if found is None:
            raise DomainError("DISH_NOT_FOUND", f"No dish has id {dish_id}.")
        dish, restaurant = found
        raise_violations(check_dish(user, dish, restaurant, hours_check_time()))
        now = clock.now()
        current = await carts.lock_cart(conn, user.id, now)
        await conversations.unbind_questions(conn, user.id)
        if current not in (None, restaurant.id) and not replace_cart:
            other = await catalog.get_restaurant(conn, current)
            raise DomainError(
                "CART_RESTAURANT_MISMATCH",
                f"The cart already has items from {other.name} ({other.id}); {dish.name} is "
                f"from {restaurant.name} ({restaurant.id}).",
                HINTS["CART_RESTAURANT_MISMATCH"].format(name=other.name),
            )
        if current != restaurant.id:
            await carts.clear_items(conn, user.id)
            await carts.set_restaurant(conn, user.id, restaurant.id, now)
        await carts.add_item(conn, user.id, dish.id, quantity)
        return await _view(conn, user)


async def update(user: Profile, dish_id: str, quantity: int) -> CartView:
    _check_quantity(quantity, allow_zero=True)
    async with db.connection() as conn:
        now = clock.now()
        await carts.lock_cart(conn, user.id, now)
        await conversations.unbind_questions(conn, user.id)
        if quantity == 0:
            found = await carts.delete_item(conn, user.id, dish_id)
        else:
            found = await carts.set_quantity(conn, user.id, dish_id, quantity)
        if not found:
            raise DomainError("NOT_IN_CART", f"Dish {dish_id} is not in the cart.")
        restaurant, lines = await carts.contents(conn, user.id)
        if not lines:
            await carts.set_restaurant(conn, user.id, None, now)
        return build_view(user, restaurant, lines)


async def clear(user: Profile) -> CartView:
    async with db.connection() as conn:
        now = clock.now()
        await carts.lock_cart(conn, user.id, now)
        await conversations.unbind_questions(conn, user.id)
        await carts.clear_items(conn, user.id)
        await carts.set_restaurant(conn, user.id, None, now)
        return await _view(conn, user)
