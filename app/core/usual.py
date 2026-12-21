from collections import Counter
from typing import Any

from app.models import UsualOrder

WINDOW = 10


def pick_usual(orders_newest_first: list[dict[str, Any]]) -> UsualOrder | None:
    eaten = [o for o in orders_newest_first[:WINDOW] if o["cancelled_at"] is None]
    if not eaten:
        return None
    restaurant_id, restaurant_orders = Counter(o["restaurant_id"] for o in eaten).most_common(1)[0]
    there = [o for o in eaten if o["restaurant_id"] == restaurant_id]
    names = {line["dish_id"]: line["name"] for o in reversed(there) for line in o["lines"]}
    dish_counts = Counter(
        d for o in there for d in dict.fromkeys(li["dish_id"] for li in o["lines"])
    )
    dish_id = dish_counts.most_common(1)[0][0]
    return UsualOrder(
        restaurant_id=restaurant_id,
        restaurant_name=there[0]["restaurant_name"],
        dish_id=dish_id,
        dish_name=names[dish_id],
        restaurant_orders=restaurant_orders,
        orders_considered=len(eaten),
    )
