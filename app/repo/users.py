from typing import Any
from uuid import UUID

from psycopg import AsyncConnection


async def insert_user(conn: AsyncConnection, fields: dict[str, Any]) -> dict[str, Any]:
    cur = await conn.execute(
        "INSERT INTO users (email, pw_hash, name, city, address_text, lat, lng, diet, allergens,"
        " default_budget, is_eval, created_at) VALUES (%(email)s, %(pw_hash)s, %(name)s,"
        " %(city)s, %(address_text)s, %(lat)s, %(lng)s, %(diet)s, %(allergens)s,"
        " %(default_budget)s, %(is_eval)s, %(created_at)s) RETURNING id, email, name, city,"
        " address_text, lat, lng, diet, allergens, default_budget, is_eval",
        fields,
    )
    return await cur.fetchone()


async def get_login(conn: AsyncConnection, email: str) -> dict[str, Any] | None:
    cur = await conn.execute(
        "SELECT pw_hash, id, email, name, city, address_text, lat, lng, diet, allergens,"
        " default_budget, is_eval FROM users WHERE email = %s",
        (email,),
    )
    return await cur.fetchone()


async def update_profile(
    conn: AsyncConnection, user_id: UUID, fields: dict[str, Any]
) -> dict[str, Any]:
    cur = await conn.execute(
        "UPDATE users SET name = %(name)s, city = %(city)s, address_text = %(address_text)s,"
        " lat = %(lat)s, lng = %(lng)s, diet = %(diet)s, allergens = %(allergens)s,"
        " default_budget = %(default_budget)s WHERE id = %(user_id)s RETURNING id, email, name,"
        " city, address_text, lat, lng, diet, allergens, default_budget, is_eval",
        {**fields, "user_id": user_id},
    )
    return await cur.fetchone()


async def lock_restrictions(conn: AsyncConnection, user_id: UUID) -> dict[str, Any]:
    cur = await conn.execute(
        "SELECT diet, allergens FROM users WHERE id = %s FOR NO KEY UPDATE", (user_id,)
    )
    return await cur.fetchone()


async def set_restrictions(
    conn: AsyncConnection, user_id: UUID, diet: str, allergens: list[str]
) -> dict[str, Any]:
    cur = await conn.execute(
        "UPDATE users SET diet = %s, allergens = %s WHERE id = %s RETURNING id, email, name,"
        " city, address_text, lat, lng, diet, allergens, default_budget, is_eval",
        (diet, allergens, user_id),
    )
    return await cur.fetchone()
