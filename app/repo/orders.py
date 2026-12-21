from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb


async def insert(conn: AsyncConnection, fields: dict[str, Any]) -> dict[str, Any]:
    cur = await conn.execute(
        "INSERT INTO orders (user_id, restaurant_id, lines, total, address_snapshot, eta_minutes,"
        " max_prep_minutes, placed_at, confirmation_id) VALUES (%(user_id)s, %(restaurant_id)s,"
        " %(lines)s, %(total)s, %(address)s, %(eta_minutes)s, %(max_prep_minutes)s,"
        " %(placed_at)s, %(confirmation_id)s) RETURNING id, placed_at",
        {**fields, "lines": Jsonb(fields["lines"]), "address": Jsonb(fields["address"])},
    )
    return await cur.fetchone()


async def get(
    conn: AsyncConnection, user_id: UUID, order_id: UUID | None, lock: bool = False
) -> dict[str, Any] | None:
    if order_id is None:
        cur = await conn.execute(
            "SELECT o.*, r.name AS restaurant_name FROM orders o"
            " JOIN restaurants r ON r.id = o.restaurant_id"
            " WHERE o.user_id = %s ORDER BY o.placed_at DESC LIMIT 1",
            (user_id,),
        )
    elif lock:
        cur = await conn.execute(
            "SELECT o.*, r.name AS restaurant_name FROM orders o"
            " JOIN restaurants r ON r.id = o.restaurant_id"
            " WHERE o.user_id = %s AND o.id = %s FOR UPDATE OF o",
            (user_id, order_id),
        )
    else:
        cur = await conn.execute(
            "SELECT o.*, r.name AS restaurant_name FROM orders o"
            " JOIN restaurants r ON r.id = o.restaurant_id WHERE o.user_id = %s AND o.id = %s",
            (user_id, order_id),
        )
    return await cur.fetchone()


async def recent(conn: AsyncConnection, user_id: UUID, limit: int) -> list[dict[str, Any]]:
    cur = await conn.execute(
        "SELECT o.*, r.name AS restaurant_name FROM orders o"
        " JOIN restaurants r ON r.id = o.restaurant_id"
        " WHERE o.user_id = %s ORDER BY o.placed_at DESC LIMIT %s",
        (user_id, limit),
    )
    return await cur.fetchall()


async def cancel(conn: AsyncConnection, order_id: UUID, now: datetime) -> None:
    await conn.execute("UPDATE orders SET cancelled_at = %s WHERE id = %s", (now, order_id))
