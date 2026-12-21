import json
from functools import cache
from pathlib import Path
from uuid import UUID

from app.models import Dish, Profile, Restaurant

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


@cache
def restaurants() -> list[Restaurant]:
    rows = json.loads((RAW / "restaurants.json").read_text(encoding="utf-8"))
    return [Restaurant(**r) for r in rows]


@cache
def dishes() -> dict[str, Dish]:
    rows = json.loads((RAW / "dishes.json").read_text(encoding="utf-8"))
    return {d["id"]: Dish(**d) for d in rows}


def profile(diet: str = "nonveg", allergens: list[str] | None = None) -> Profile:
    return Profile(
        id=UUID(int=1),
        email="u@example.com",
        name="U",
        city="Bengaluru",
        address_text="x",
        lat=12.96801,
        lng=77.58710,
        diet=diet,
        allergens=allergens or [],
        default_budget=500,
        is_eval=True,
    )


def restaurant(rid: str) -> Restaurant:
    return next(r for r in restaurants() if r.id == rid)
