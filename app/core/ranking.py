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


def sort_matches(matches: Iterable[Match], by_eta: bool) -> list[Match]:
    def key(m: Match) -> tuple[float, float, str]:
        if by_eta:
            return (m.eta_minutes, -m.restaurant.rating, m.restaurant.id)
        return (-m.restaurant.rating, m.eta_minutes, m.restaurant.id)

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
        q.max_price is None or d.price <= q.max_price,
        q.max_eta_minutes is None or eta_minutes <= q.max_eta_minutes,
        q.min_spice is None or d.spice_level >= q.min_spice,
        q.max_spice is None or d.spice_level <= q.max_spice,
    )
    return all(checks)
