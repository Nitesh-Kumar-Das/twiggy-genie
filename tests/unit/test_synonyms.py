import pytest

from app.core.eta import CITY_POINTS
from app.core.synonyms import CITY_ALIASES, normalise_allergens, normalise_city

ROWS = {
    "peanut": "peanut, peanuts, groundnut, groundnuts, moongphali",
    "tree_nut": "tree nut, tree nuts, tree_nut, cashew, kaju, almond, badam, pistachio, pista, "
    "walnut",
    "dairy": "dairy, milk, lactose, cheese, paneer, butter, ghee, curd, dahi",
    "gluten": "gluten, wheat, maida, atta",
    "soy": "soy, soya, soybean, tofu",
    "egg": "egg, eggs, anda",
    "shellfish": "shellfish, prawn, prawns, shrimp, crab, lobster, jhinga",
}
CASES = [(w, c) for c, words in ROWS.items() for w in words.split(", ")]


@pytest.mark.parametrize(("word", "canonical"), CASES)
def test_every_synonym_maps_to_its_canonical(word, canonical) -> None:
    assert normalise_allergens([word]) == [canonical]


@pytest.mark.parametrize("word", ["nuts", "nut", " NUTS "])
def test_generic_nuts_blocks_both(word) -> None:
    assert normalise_allergens([word]) == ["peanut", "tree_nut"]


def test_case_whitespace_and_duplicates() -> None:
    assert normalise_allergens(["  Paneer", "MILK", "kaju"]) == ["dairy", "tree_nut"]


@pytest.mark.parametrize("word", ["fish", "", "peanutbutter"])
def test_unknown_raises(word) -> None:
    with pytest.raises(ValueError, match="unknown allergen"):
        normalise_allergens(["dairy", word])


@pytest.mark.parametrize(
    ("value", "city"),
    [
        ("Bengaluru", "Bengaluru"),
        (" bangalore ", "Bengaluru"),
        ("BOMBAY", "Mumbai"),
        ("New Delhi", "Delhi"),
        ("madras", "Chennai"),
        ("pune", "Pune"),
        ("Hyderabad", "Hyderabad"),
    ],
)
def test_normalise_city(value, city) -> None:
    assert normalise_city(value) == city


def test_every_city_alias_has_a_default_point() -> None:
    assert set(CITY_ALIASES.values()) == set(CITY_POINTS)


def test_unknown_city_raises() -> None:
    with pytest.raises(ValueError, match="unknown city"):
        normalise_city("Kolkata")
