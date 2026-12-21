import pytest

from app.core.synonyms import normalise_allergens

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
