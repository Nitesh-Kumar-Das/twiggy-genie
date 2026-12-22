import pytest

from app.core.eta import CITY_POINTS
from app.core.synonyms import CITY_ALIASES, normalise_allergens, normalise_city, read_query_words
from app.models import SearchQuery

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


@pytest.mark.parametrize(
    ("query", "text", "min_spice", "max_spice"),
    [
        ("teekha paneer", "paneer", 3, None),
        ("Spicy noodles", "noodles", 3, None),
        ("kam teekha paneer", "paneer", None, 2),
        ("less spicy", None, None, 2),
        ("non spicy paneer", "paneer", None, 2),
        ("non-spicy paneer", "paneer", None, 2),
        ("no spicy paneer", "paneer", None, 2),
        ("bina teekha paneer", "paneer", None, 2),
        ("without spicy food", "food", None, 2),
        ("do masala dosa", "masala dosa", None, None),
        ("teen chicken biryani", "chicken biryani", None, None),
        ("two", None, None, None),
    ],
)
def test_B1_spice_and_number_words_leave_the_search_text(query, text, min_spice, max_spice) -> None:
    q = read_query_words(SearchQuery(query=query))
    assert (q.query, q.min_spice, q.max_spice) == (text, min_spice, max_spice)


def test_B1_a_stricter_spice_filter_from_the_caller_wins() -> None:
    assert read_query_words(SearchQuery(query="spicy", min_spice=4)).min_spice == 4
    assert read_query_words(SearchQuery(query="kam teekha", max_spice=1)).max_spice == 1


@pytest.mark.parametrize("query", ["Spice House 7", "Meghana's", None])
def test_B1_queries_without_those_words_are_unchanged(query) -> None:
    q = SearchQuery(query=query)
    assert read_query_words(q) == q
