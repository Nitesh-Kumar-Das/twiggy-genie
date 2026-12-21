from datetime import datetime
from uuid import UUID

from psycopg import AsyncConnection

from app.models import Dish, Restaurant


async def lock_cart(conn: AsyncConnection, user_id: UUID, now: datetime) -> str | None:
    await conn.execute(
        "INSERT INTO carts (user_id, restaurant_id, updated_at) VALUES (%s, NULL, %s)"
        " ON CONFLICT (user_id) DO NOTHING",
        (user_id, now),
    )
    cur = await conn.execute(
        "SELECT restaurant_id FROM carts WHERE user_id = %s FOR UPDATE", (user_id,)
    )
    row = await cur.fetchone()
    return row["restaurant_id"]


async def set_restaurant(
    conn: AsyncConnection, user_id: UUID, restaurant_id: str | None, now: datetime
) -> None:
    await conn.execute(
        "UPDATE carts SET restaurant_id = %s, updated_at = %s WHERE user_id = %s",
        (restaurant_id, now, user_id),
    )


async def clear_items(conn: AsyncConnection, user_id: UUID) -> None:
    await conn.execute("DELETE FROM cart_items WHERE user_id = %s", (user_id,))


async def add_item(conn: AsyncConnection, user_id: UUID, dish_id: str, quantity: int) -> None:
    await conn.execute(
        "INSERT INTO cart_items (user_id, dish_id, quantity) VALUES (%s, %s, %s)"
        " ON CONFLICT (user_id, dish_id)"
        " DO UPDATE SET quantity = LEAST(cart_items.quantity + EXCLUDED.quantity, 20)",
        (user_id, dish_id, quantity),
    )


async def set_quantity(conn: AsyncConnection, user_id: UUID, dish_id: str, quantity: int) -> bool:
    cur = await conn.execute(
        "UPDATE cart_items SET quantity = %s WHERE user_id = %s AND dish_id = %s",
        (quantity, user_id, dish_id),
    )
    return cur.rowcount == 1


async def delete_item(conn: AsyncConnection, user_id: UUID, dish_id: str) -> bool:
    cur = await conn.execute(
        "DELETE FROM cart_items WHERE user_id = %s AND dish_id = %s", (user_id, dish_id)
    )
    return cur.rowcount == 1


async def contents(
    conn: AsyncConnection, user_id: UUID
) -> tuple[Restaurant | None, list[tuple[Dish, int]]]:
    cur = await conn.execute(
        "SELECT r.id, r.name, r.city, r.cuisine, r.description, r.lat, r.lng,"
        " r.rating::float8 AS rating, r.open_hours, r.is_open, r.price_band"
        " FROM carts c JOIN restaurants r ON r.id = c.restaurant_id WHERE c.user_id = %s",
        (user_id,),
    )
    row = await cur.fetchone()
    if row is None:
        return None, []
    cur = await conn.execute(
        "SELECT d.id, d.restaurant_id, d.name, d.veg_type, d.jain_friendly, d.spice_level,"
        " d.allergens, d.price, d.prep_minutes, d.rating::float8 AS rating, i.quantity"
        " FROM cart_items i JOIN dishes d ON d.id = i.dish_id WHERE i.user_id = %s"
        " ORDER BY d.id",
        (user_id,),
    )
    lines = []
    for r in await cur.fetchall():
        quantity = r.pop("quantity")
        lines.append((Dish(**r), quantity))
    return Restaurant(**row), lines
