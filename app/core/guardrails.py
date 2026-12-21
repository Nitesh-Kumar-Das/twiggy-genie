from dataclasses import dataclass
from datetime import datetime

from app.core.diet import diet_allows
from app.core.hours import open_now
from app.models import Dish, Profile, Restaurant

HIGH_VALUE_THRESHOLD = 2000


@dataclass(frozen=True)
class Violation:
    code: str
    dish_id: str | None
    message: str


def _closed(restaurant: Restaurant, now: datetime | None) -> Violation | None:
    if restaurant.is_open and (now is None or open_now(restaurant.open_hours, now)):
        return None
    when = "today" if not restaurant.is_open else f"now (hours {restaurant.open_hours} IST)"
    return Violation(
        "RESTAURANT_CLOSED", None, f"BLOCKED: {restaurant.name} ({restaurant.id}) is closed {when}."
    )


def _dish_rules(profile: Profile, dish: Dish) -> list[Violation]:
    found = []
    if not diet_allows(profile.diet, dish):
        kind = "not Jain-friendly" if profile.diet == "jain" else dish.veg_type
        found.append(
            Violation(
                "DIET_VIOLATION",
                dish.id,
                f'BLOCKED: "{dish.name}" ({dish.id}) is {kind}, but this user\'s diet is '
                f"{profile.diet}.",
            )
        )
    hits = [a for a in dish.allergens if a in profile.allergens]
    if hits:
        found.append(
            Violation(
                "ALLERGEN_VIOLATION",
                dish.id,
                f'BLOCKED: "{dish.name}" ({dish.id}) contains {", ".join(hits)}, which is in '
                "this user's allergen list.",
            )
        )
    return found


def check_dish(
    profile: Profile, dish: Dish, restaurant: Restaurant, now: datetime | None = None
) -> list[Violation]:
    closed = _closed(restaurant, now)
    return ([closed] if closed else []) + _dish_rules(profile, dish)


def check_cart(
    profile: Profile, dishes: list[Dish], restaurant: Restaurant, now: datetime | None = None
) -> list[Violation]:
    closed = _closed(restaurant, now)
    found = [closed] if closed else []
    rules = [v for d in dishes for v in _dish_rules(profile, d)]
    for code in ("DIET_VIOLATION", "ALLERGEN_VIOLATION"):
        found += [v for v in rules if v.code == code]
    return found


def check_amount(total: int, acknowledge_total: int | None) -> list[Violation]:
    if total <= HIGH_VALUE_THRESHOLD or acknowledge_total == total:
        return []
    if acknowledge_total is None:
        message = f"Total ₹{total} is above ₹{HIGH_VALUE_THRESHOLD} and needs acknowledge_total."
        return [Violation("AMOUNT_ACK_REQUIRED", None, message)]
    message = f"acknowledge_total ₹{acknowledge_total} does not match the total ₹{total}."
    return [Violation("AMOUNT_ACK_MISMATCH", None, message)]
