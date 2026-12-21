import json
from functools import cache
from pathlib import Path

from app.models import Dish, Restaurant

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


@cache
def restaurants() -> list[Restaurant]:
    rows = json.loads((RAW / "restaurants.json").read_text(encoding="utf-8"))
    return [Restaurant(**r) for r in rows]


@cache
def dishes() -> dict[str, Dish]:
    rows = json.loads((RAW / "dishes.json").read_text(encoding="utf-8"))
    return {d["id"]: Dish(**d) for d in rows}
