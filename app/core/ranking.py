import difflib
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from app.core.diet import diet_allows
from app.models import Allergen, Diet, Dish, Restaurant, SearchQuery


@dataclass(frozen=True)
class Match:
    restaurant: Restaurant
    eta_minutes: int
    dishes: list[Dish]


def profile_reasons(diet: Diet, allergens: Iterable[Allergen], dish: Dish) -> list[str]:
    reasons = [] if diet_allows(diet, dish) else [f"not {diet}"]
    blocked = set(allergens)
    return reasons + [f"contains {a}" for a in dish.allergens if a in blocked]


def hidden_matches(
    diet: Diet, allergens: Iterable[Allergen], dishes: Iterable[Dish]
) -> list[dict[str, str | int]]:
    allergens = list(allergens)
    counts = Counter(r for d in dishes for r in profile_reasons(diet, allergens, d))
    return [
        {"reason": reason, "count": count}
        for reason, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


MEAL_CUISINES: dict[str, frozenset[str]] = {
    "breakfast": frozenset({"South Indian", "Healthy"}),
    "lunch": frozenset({"North Indian", "Biryani", "South Indian"}),
    "snacks": frozenset({"Street Food", "Desserts"}),
    "dinner": frozenset({"North Indian", "Biryani", "Chinese", "Seafood"}),
    "late night": frozenset({"Biryani", "Street Food", "Desserts"}),
}
MEAL_BONUS = 0.3


def sort_matches(matches: Iterable[Match], by_eta: bool, meal: str | None = None) -> list[Match]:
    boosted = MEAL_CUISINES.get(meal or "", frozenset())

    def key(m: Match) -> tuple[float, float, str]:
        bonus = MEAL_BONUS if m.restaurant.cuisine in boosted else 0
        rating = round(m.restaurant.rating + bonus, 2)
        if by_eta:
            return (m.eta_minutes, -rating, m.restaurant.id)
        return (-rating, m.eta_minutes, m.restaurant.id)

    return sorted(matches, key=key)


def top_dishes(dishes: Iterable[Dish], n: int = 3) -> list[Dish]:
    return sorted(dishes, key=lambda d: (-d.rating, d.id))[:n]


def did_you_mean(query: str, names: Iterable[str]) -> list[str]:
    by_lower = {name.lower(): name for name in names}
    close = difflib.get_close_matches(query.lower(), by_lower, n=3, cutoff=0.5)
    return [by_lower[c] for c in close]


def has_all_words(query: str, text: str) -> bool:
    words = re.findall(r"\w+", text.lower())
    return all(any(w.startswith(q) for w in words) for q in re.findall(r"\w+", query.lower()))


def matches_request(
    q: SearchQuery, r: Restaurant, d: Dish, eta_minutes: int, dish_query: bool
) -> bool:
    checks = (
        q.query is None
        or has_all_words(q.query, d.name if dish_query else f"{r.name} {r.cuisine}"),
        not q.veg_only or d.veg_type == "veg",
        not q.jain_only or d.jain_friendly,
        q.max_price is None or d.price <= q.max_price,
        q.max_eta_minutes is None or eta_minutes <= q.max_eta_minutes,
        q.min_spice is None or d.spice_level >= q.min_spice,
        q.max_spice is None or d.spice_level <= q.max_spice,
    )
    return all(checks)
