import re
from collections.abc import Iterable

from app.models import Allergen, SearchQuery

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


SPICY = 3
NOT_SPICY = "(?:non|no|not|bina|without) (?:teekh[aie]|spicy)|kam teekh[aie]|less spicy|mild"
SPICE_WORDS: tuple[tuple[str, int | None, int | None], ...] = (
    (NOT_SPICY, None, SPICY - 1),
    ("teekh[aie]|spicy", SPICY, None),
)
NUMBER_WORDS = frozenset(
    {"ek", "do", "teen", "char", "chaar", "paanch", "one", "two", "three", "four", "five"}
)


def read_query_words(q: SearchQuery) -> SearchQuery:
    words = re.findall(r"\w+", (q.query or "").lower())
    text = " ".join(words)
    min_spice, max_spice = q.min_spice, q.max_spice
    for pattern, low, high in SPICE_WORDS:
        text, found = re.subn(rf"\b(?:{pattern})\b", " ", text)
        if found and low is not None:
            min_spice = max(low, min_spice or 0)
        if found and high is not None:
            max_spice = high if max_spice is None else min(high, max_spice)
    kept = [w for w in text.split() if w not in NUMBER_WORDS]
    if kept == words:
        return q
    update = {"query": " ".join(kept) or None, "min_spice": min_spice, "max_spice": max_spice}
    return q.model_copy(update=update)
