from collections.abc import Iterable

from app.models import Allergen

_GROUPS: dict[Allergen, tuple[str, ...]] = {
    "peanut": ("peanut", "peanuts", "groundnut", "groundnuts", "moongphali"),
    "tree_nut": (
        "tree nut",
        "tree nuts",
        "tree_nut",
        "cashew",
        "kaju",
        "almond",
        "badam",
        "pistachio",
        "pista",
        "walnut",
    ),
    "dairy": ("dairy", "milk", "lactose", "cheese", "paneer", "butter", "ghee", "curd", "dahi"),
    "gluten": ("gluten", "wheat", "maida", "atta"),
    "soy": ("soy", "soya", "soybean", "tofu"),
    "egg": ("egg", "eggs", "anda"),
    "shellfish": ("shellfish", "prawn", "prawns", "shrimp", "crab", "lobster", "jhinga"),
}

SYNONYMS: dict[str, tuple[Allergen, ...]] = {
    word: (canonical,) for canonical, words in _GROUPS.items() for word in words
}
SYNONYMS["nuts"] = SYNONYMS["nut"] = ("peanut", "tree_nut")


def normalise_allergens(values: Iterable[str]) -> list[Allergen]:
    found: set[Allergen] = set()
    for value in values:
        key = value.strip().lower()
        if key not in SYNONYMS:
            raise ValueError(f"unknown allergen: {value!r}")
        found.update(SYNONYMS[key])
    return sorted(found)


CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "madras": "Chennai",
    "pune": "Pune",
}


def normalise_city(value: str) -> str:
    key = value.strip().lower()
    if key not in CITY_ALIASES:
        raise ValueError(f"unknown city: {value!r}")
    return CITY_ALIASES[key]
