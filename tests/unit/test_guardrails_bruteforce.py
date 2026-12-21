from app.core.guardrails import check_dish
from tests.unit.dataset import dishes, profile, restaurant

DIETS = ["jain", "veg", "eggetarian", "nonveg"]
ALLERGEN_SETS = [
    [],
    ["dairy"],
    ["gluten"],
    ["soy"],
    ["peanut"],
    ["tree_nut"],
    ["egg"],
    ["shellfish"],
]
ALLOWED_VEG_TYPES = {
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def should_block(diet: str, allergens: list[str], d) -> bool:
    diet_ok = d.jain_friendly if diet == "jain" else d.veg_type in ALLOWED_VEG_TYPES[diet]
    return not diet_ok or bool(set(d.allergens) & set(allergens))


def test_I1_bruteforce_every_dish_diet_and_allergen() -> None:
    open_r = restaurant("R001")
    checked = 0
    for diet in DIETS:
        for allergens in ALLERGEN_SETS:
            p = profile(diet, allergens)
            for d in dishes().values():
                assert bool(check_dish(p, d, open_r)) == should_block(diet, allergens, d), (
                    diet,
                    allergens,
                    d.id,
                )
                checked += 1
    assert checked == 3000 * 4 * 8
