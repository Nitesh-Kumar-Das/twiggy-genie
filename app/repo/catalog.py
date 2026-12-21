from psycopg import AsyncConnection

from app.models import Dish, Restaurant


async def city_catalog(conn: AsyncConnection, city: str) -> tuple[list[Restaurant], list[Dish]]:
    cur = await conn.execute(
        "SELECT id, name, city, cuisine, description, lat, lng, rating::float8 AS rating,"
        " open_hours, is_open, price_band FROM restaurants WHERE city = %s ORDER BY id",
        (city,),
    )
    restaurants = [Restaurant(**row) for row in await cur.fetchall()]
    cur = await conn.execute(
        "SELECT d.id, d.restaurant_id, d.name, d.veg_type, d.jain_friendly, d.spice_level,"
        " d.allergens, d.price, d.prep_minutes, d.rating::float8 AS rating FROM dishes d"
        " JOIN restaurants r ON r.id = d.restaurant_id WHERE r.city = %s ORDER BY d.id",
        (city,),
    )
    return restaurants, [Dish(**row) for row in await cur.fetchall()]


async def get_restaurant(conn: AsyncConnection, restaurant_id: str) -> Restaurant | None:
    cur = await conn.execute(
        "SELECT id, name, city, cuisine, description, lat, lng, rating::float8 AS rating,"
        " open_hours, is_open, price_band FROM restaurants WHERE id = %s",
        (restaurant_id,),
    )
    row = await cur.fetchone()
    return None if row is None else Restaurant(**row)


async def menu(conn: AsyncConnection, restaurant_id: str) -> tuple[Restaurant | None, list[Dish]]:
    restaurant = await get_restaurant(conn, restaurant_id)
    if restaurant is None:
        return None, []
    cur = await conn.execute(
        "SELECT id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price,"
        " prep_minutes, rating::float8 AS rating FROM dishes WHERE restaurant_id = %s ORDER BY id",
        (restaurant_id,),
    )
    return restaurant, [Dish(**r) for r in await cur.fetchall()]


async def dish_with_restaurant(
    conn: AsyncConnection, dish_id: str
) -> tuple[Dish, Restaurant] | None:
    cur = await conn.execute(
        "SELECT id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price,"
        " prep_minutes, rating::float8 AS rating FROM dishes WHERE id = %s",
        (dish_id,),
    )
    row = await cur.fetchone()
    if row is None:
        return None
    restaurant = await get_restaurant(conn, row["restaurant_id"])
    return Dish(**row), restaurant
