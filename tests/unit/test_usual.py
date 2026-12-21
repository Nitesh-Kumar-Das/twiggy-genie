from datetime import UTC, datetime

from app.core.usual import pick_usual


def order(rid: str, dishes: list[str], cancelled: bool = False) -> dict:
    return {
        "restaurant_id": rid,
        "restaurant_name": f"Name {rid}",
        "cancelled_at": datetime(2026, 12, 21, tzinfo=UTC) if cancelled else None,
        "lines": [{"dish_id": d, "name": f"Dish {d}"} for d in dishes],
    }


def test_G2_no_orders_means_no_usual() -> None:
    assert pick_usual([]) is None
    assert pick_usual([order("R001", ["D0001"], cancelled=True)]) is None


def test_G2_most_frequent_restaurant_then_dish_there() -> None:
    usual = pick_usual(
        [
            order("R002", ["D0100"]),
            order("R001", ["D0001", "D0002"]),
            order("R001", ["D0002"]),
            order("R001", ["D0003", "D0003"]),
        ]
    )
    assert (usual.restaurant_id, usual.restaurant_name) == ("R001", "Name R001")
    assert (usual.dish_id, usual.dish_name) == ("D0002", "Dish D0002")
    assert (usual.restaurant_orders, usual.orders_considered) == (3, 4)


def test_G2_ties_go_to_the_most_recent_order() -> None:
    usual = pick_usual([order("R002", ["D0100"]), order("R001", ["D0001"])])
    assert (usual.restaurant_id, usual.dish_id) == ("R002", "D0100")


def test_G2_cancelled_orders_and_orders_past_ten_do_not_count() -> None:
    recent = [order("R001", ["D0001"], cancelled=True)] * 3 + [order("R002", ["D0100"])]
    older = [order("R001", ["D0001"])] * 9
    usual = pick_usual(recent + older)
    assert usual.restaurant_id == "R001"
    assert usual.orders_considered == 7
    assert pick_usual(recent).restaurant_id == "R002"
