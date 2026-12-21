import pytest

from app.core.diet import diet_allows, stricter_diet
from tests.unit.dataset import dishes


def make(veg_type: str, jain: bool):
    return dishes()["D0001"].model_copy(update={"veg_type": veg_type, "jain_friendly": jain})


@pytest.mark.parametrize(
    ("diet", "veg_type", "jain", "allowed"),
    [
        ("jain", "veg", True, True),
        ("jain", "veg", False, False),
        ("jain", "egg", False, False),
        ("jain", "nonveg", False, False),
        ("veg", "veg", False, True),
        ("veg", "egg", False, False),
        ("veg", "nonveg", False, False),
        ("eggetarian", "veg", False, True),
        ("eggetarian", "egg", False, True),
        ("eggetarian", "nonveg", False, False),
        ("nonveg", "veg", False, True),
        ("nonveg", "egg", False, True),
        ("nonveg", "nonveg", False, True),
    ],
)
def test_diet_allows_matrix(diet, veg_type, jain, allowed) -> None:
    assert diet_allows(diet, make(veg_type, jain)) is allowed


@pytest.mark.parametrize(
    ("a", "b", "stricter"),
    [
        ("jain", "veg", "jain"),
        ("veg", "jain", "jain"),
        ("veg", "eggetarian", "veg"),
        ("nonveg", "eggetarian", "eggetarian"),
        ("nonveg", "nonveg", "nonveg"),
    ],
)
def test_stricter_diet(a, b, stricter) -> None:
    assert stricter_diet(a, b) == stricter
