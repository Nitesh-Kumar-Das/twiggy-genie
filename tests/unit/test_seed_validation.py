import pytest
from pydantic import ValidationError

from app.models import Dish

GOOD = {
    "id": "D0001",
    "restaurant_id": "R001",
    "name": "Mysore Masala Dosa",
    "veg_type": "veg",
    "jain_friendly": False,
    "spice_level": 2,
    "allergens": [],
    "price": 343,
    "prep_minutes": 15,
    "rating": 4.1,
}


def test_valid_dish_is_accepted() -> None:
    assert Dish.model_validate(GOOD).id == "D0001"


@pytest.mark.parametrize(
    "change",
    [
        {"veg_type": "vegan"},
        {"allergens": ["nuts"]},
        {"id": "1"},
        {"jain_friendly": "true"},
        {"spice_level": 6},
        {"extra": "x"},
    ],
)
def test_bad_dish_is_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Dish.model_validate(GOOD | change)
