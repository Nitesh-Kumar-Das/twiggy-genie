from app.models import Diet, Dish

STRICTNESS: tuple[Diet, ...] = ("jain", "veg", "eggetarian", "nonveg")


def diet_allows(diet: Diet, dish: Dish) -> bool:
    if diet == "jain":
        return dish.jain_friendly
    if diet == "veg":
        return dish.veg_type == "veg"
    if diet == "eggetarian":
        return dish.veg_type in ("veg", "egg")
    return True


def stricter_diet(a: Diet, b: Diet) -> Diet:
    return min(a, b, key=STRICTNESS.index)
