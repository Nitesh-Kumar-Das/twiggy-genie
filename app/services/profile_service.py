from typing import Any
from uuid import UUID

from app import db
from app.core.diet import stricter_diet
from app.core.eta import CITY_POINTS
from app.core.synonyms import normalise_allergens, normalise_city
from app.errors import DomainError
from app.models import Diet, Profile, ProfileIn
from app.repo import users


def checked_city(value: str) -> str:
    try:
        return normalise_city(value)
    except ValueError:
        raise DomainError("UNKNOWN_CITY", f"City {value!r} is not served.") from None


def checked_allergens(values: list[str]) -> list[str]:
    try:
        return normalise_allergens(values)
    except ValueError as e:
        raise DomainError("UNKNOWN_ALLERGEN", f"Rejected: {e}.") from None


def profile_fields(data: ProfileIn) -> dict[str, Any]:
    city = checked_city(data.city)
    lat, lng = (data.lat, data.lng) if data.lat is not None else CITY_POINTS[city]
    return {
        "name": data.name,
        "city": city,
        "address_text": data.address_text,
        "lat": lat,
        "lng": lng,
        "diet": data.diet,
        "allergens": checked_allergens(data.allergens),
        "default_budget": data.default_budget,
    }


async def update(user_id: UUID, data: ProfileIn) -> Profile:
    fields = profile_fields(data)
    async with db.connection() as conn:
        return Profile(**await users.update_profile(conn, user_id, fields))


async def tighten(user: Profile, diet: Diet | None, allergens: list[str] | None) -> Profile:
    added = checked_allergens(allergens or [])
    async with db.connection() as conn:
        current = await users.lock_restrictions(conn, user.id)
        new_diet = current["diet"] if diet is None else diet
        if stricter_diet(new_diet, current["diet"]) != new_diet:
            raise DomainError(
                "CANNOT_LOOSEN",
                f"Diet {new_diet} is looser than this user's current diet {current['diet']}; "
                "tools can only make dietary restrictions stricter.",
            )
        merged = sorted(set(current["allergens"]) | set(added))
        return Profile(**await users.set_restrictions(conn, user.id, new_diet, merged))
