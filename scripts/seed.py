import json
from pathlib import Path

import psycopg
from pydantic import TypeAdapter

from app.config import settings
from app.models import Dish, Restaurant

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

UPSERT_RESTAURANT = """
INSERT INTO restaurants (id, name, city, cuisine, description, lat, lng, rating, open_hours,
                         is_open, price_band)
VALUES (%(id)s, %(name)s, %(city)s, %(cuisine)s, %(description)s, %(lat)s, %(lng)s, %(rating)s,
        %(open_hours)s, %(is_open)s, %(price_band)s)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name, city = EXCLUDED.city, cuisine = EXCLUDED.cuisine,
    description = EXCLUDED.description, lat = EXCLUDED.lat, lng = EXCLUDED.lng,
    rating = EXCLUDED.rating, open_hours = EXCLUDED.open_hours, is_open = EXCLUDED.is_open,
    price_band = EXCLUDED.price_band
"""

UPSERT_DISH = """
INSERT INTO dishes (id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens,
                    price, prep_minutes, rating)
VALUES (%(id)s, %(restaurant_id)s, %(name)s, %(veg_type)s, %(jain_friendly)s, %(spice_level)s,
        %(allergens)s, %(price)s, %(prep_minutes)s, %(rating)s)
ON CONFLICT (id) DO UPDATE SET
    restaurant_id = EXCLUDED.restaurant_id, name = EXCLUDED.name, veg_type = EXCLUDED.veg_type,
    jain_friendly = EXCLUDED.jain_friendly, spice_level = EXCLUDED.spice_level,
    allergens = EXCLUDED.allergens, price = EXCLUDED.price,
    prep_minutes = EXCLUDED.prep_minutes, rating = EXCLUDED.rating
"""


def load_rows() -> tuple[list[Restaurant], list[Dish]]:
    restaurants = TypeAdapter(list[Restaurant]).validate_python(
        json.loads((RAW / "restaurants.json").read_text(encoding="utf-8"))
    )
    dishes = TypeAdapter(list[Dish]).validate_python(
        json.loads((RAW / "dishes.json").read_text(encoding="utf-8"))
    )
    return restaurants, dishes


def seed(url: str) -> tuple[int, int]:
    restaurants, dishes = load_rows()
    with psycopg.connect(url, prepare_threshold=None) as conn:
        with conn.cursor() as cur:
            cur.executemany(UPSERT_RESTAURANT, [r.model_dump() for r in restaurants])
            cur.executemany(UPSERT_DISH, [d.model_dump() for d in dishes])
        restaurant_count, dish_count = conn.execute(
            "SELECT (SELECT count(*) FROM restaurants), (SELECT count(*) FROM dishes)"
        ).fetchone() or (0, 0)
    return restaurant_count, dish_count


if __name__ == "__main__":
    restaurant_count, dish_count = seed(settings.database_url)
    print(f"restaurants: {restaurant_count}, dishes: {dish_count}")
