from datetime import timedelta
from typing import Any
from uuid import UUID

from app import clock, db
from app.config import settings
from app.core.cart_hash import cart_hash
from app.core.guardrails import check_amount, check_cart
from app.core.lifecycle import OrderTimes, can_cancel, minutes_remaining, status_at, timeline
from app.core.usual import WINDOW, pick_usual
from app.errors import DomainError
from app.models import (
    CancelOut,
    CartLine,
    DeliveryAddress,
    Dish,
    OrderView,
    PlaceOut,
    PreviewOut,
    Profile,
    UsualOrder,
)
from app.repo import carts, confirmations, orders, users
from app.services.cart_service import build_view, hours_check_time, raise_violations

CONFIRMATION_TTL = timedelta(minutes=5)
NEXT_STEP = (
    "Show this preview to the user and ask them to confirm. Call place_order only after they "
    "say yes. If requires_amount_ack is true, also tell them the exact total and pass it as "
    "acknowledge_total."
)


def _parse_uuid(value: str | None) -> UUID | None:
    try:
        return None if value is None else UUID(value)
    except ValueError:
        return None


def _address(user: Profile) -> dict[str, Any]:
    return {"text": user.address_text, "lat": user.lat, "lng": user.lng}


def _hash(restaurant_id: str, lines: list[tuple[Dish, int]], user: Profile) -> str:
    return cart_hash(restaurant_id, {d.id: q for d, q in lines}, _address(user))


async def preview(user: Profile) -> PreviewOut:
    async with db.connection() as conn:
        now = clock.now()
        await carts.lock_cart(conn, user.id, now)
        restaurant, lines = await carts.contents(conn, user.id)
        if restaurant is None or not lines:
            raise DomainError("CART_EMPTY", "The cart is empty; there is nothing to preview.")
        raise_violations(check_cart(user, [d for d, _ in lines], restaurant, hours_check_time()))
        view = build_view(user, restaurant, lines)
        expires_at = now + CONFIRMATION_TTL
        confirmation_id = await confirmations.insert(
            conn,
            user.id,
            _hash(restaurant.id, lines, user),
            view.total,
            _address(user),
            now,
            expires_at,
        )
    return PreviewOut(
        confirmation_id=confirmation_id,
        expires_at=expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        lines=view.lines,
        total=view.total,
        eta_minutes=view.eta_minutes,
        delivery_address=DeliveryAddress(**_address(user)),
        over_budget=view.over_budget,
        requires_amount_ack=view.requires_amount_ack,
        warnings=view.warnings,
        next_step=NEXT_STEP,
    )


async def place(user: Profile, confirmation_id: str, acknowledge_total: int | None) -> PlaceOut:
    cid = _parse_uuid(confirmation_id)
    async with db.connection() as conn:
        now = clock.now()
        conf = None if cid is None else await confirmations.lock(conn, cid)
        if conf is None or conf["user_id"] != user.id:
            raise DomainError("CONFIRMATION_INVALID", "This confirmation id is not valid.")
        if conf["used_at"] is not None:
            raise DomainError("CONFIRMATION_USED", "This confirmation id was already used.")
        if conf["expires_at"] <= now:
            raise DomainError("CONFIRMATION_EXPIRED", "This confirmation id has expired.")
        user = user.model_copy(update=await users.lock_restrictions(conn, user.id))
        await carts.lock_cart(conn, user.id, now)
        restaurant, lines = await carts.contents(conn, user.id)
        current = _hash(restaurant.id, lines, user) if restaurant and lines else None
        if current != conf["cart_hash"]:
            raise DomainError(
                "CART_CHANGED", "The cart or delivery address changed after the preview."
            )
        raise_violations(check_cart(user, [d for d, _ in lines], restaurant, hours_check_time()))
        view = build_view(user, restaurant, lines)
        raise_violations(check_amount(view.total, acknowledge_total), total=view.total)
        row = await orders.insert(
            conn,
            {
                "user_id": user.id,
                "restaurant_id": restaurant.id,
                "lines": [line.model_dump() for line in view.lines],
                "total": view.total,
                "address": conf["address_snapshot"],
                "eta_minutes": view.eta_minutes,
                "max_prep_minutes": max(d.prep_minutes for d, _ in lines),
                "placed_at": now,
                "confirmation_id": cid,
            },
        )
        await confirmations.mark_used(conn, cid, now)
        await carts.clear_items(conn, user.id)
        await carts.set_restaurant(conn, user.id, None, now)
    return PlaceOut(
        order_id=row["id"],
        status="PLACED",
        total=view.total,
        eta_minutes=view.eta_minutes,
        placed_at=row["placed_at"],
        delivery_address=DeliveryAddress(**conf["address_snapshot"]),
    )


def _times(row: dict[str, Any]) -> OrderTimes:
    return OrderTimes(
        row["placed_at"], row["cancelled_at"], row["eta_minutes"], row["max_prep_minutes"]
    )


def _view(row: dict[str, Any]) -> OrderView:
    times, now, speed = _times(row), clock.now(), settings.sim_speed
    return OrderView(
        order_id=row["id"],
        status=status_at(times, now, speed),
        timeline=[{"status": s, "at": at} for s, at in timeline(times, now, speed)],
        eta_minutes=row["eta_minutes"],
        minutes_remaining=minutes_remaining(times, now, speed),
        restaurant_name=row["restaurant_name"],
        lines=[CartLine(**line) for line in row["lines"]],
        total=row["total"],
    )


def _not_found(order_id: str | None) -> DomainError:
    which = "The user has no orders yet." if order_id is None else f"No order {order_id}."
    return DomainError("ORDER_NOT_FOUND", which)


async def track(user: Profile, order_id: str | None = None) -> OrderView:
    oid = _parse_uuid(order_id)
    if order_id is not None and oid is None:
        raise _not_found(order_id)
    async with db.connection() as conn:
        row = await orders.get(conn, user.id, oid)
    if row is None:
        raise _not_found(order_id)
    return _view(row)


async def recent(user: Profile, limit: int = 20) -> list[OrderView]:
    async with db.connection() as conn:
        rows = await orders.recent(conn, user.id, limit)
    return [_view(row) for row in rows]


async def usual(user: Profile) -> UsualOrder | None:
    async with db.connection() as conn:
        return pick_usual(await orders.recent(conn, user.id, WINDOW))


async def cancel(user: Profile, order_id: str) -> CancelOut:
    oid = _parse_uuid(order_id)
    if oid is None:
        raise _not_found(order_id)
    async with db.connection() as conn:
        row = await orders.get(conn, user.id, oid, lock=True)
        if row is None:
            raise _not_found(order_id)
        now = clock.now()
        times = _times(row)
        if not can_cancel(times, now, settings.sim_speed):
            status = status_at(times, now, settings.sim_speed)
            raise DomainError("CANNOT_CANCEL", f"Order {order_id} is {status}; too late to cancel.")
        await orders.cancel(conn, oid, now)
    return CancelOut(order_id=oid, status="CANCELLED", cancelled_at=now)
