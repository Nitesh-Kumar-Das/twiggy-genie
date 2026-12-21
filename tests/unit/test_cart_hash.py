from app.core.cart_hash import cart_hash

ADDRESS = {"text": "12 MG Road", "lat": 12.9, "lng": 77.5}
BASE = ("R001", {"D0001": 2, "D0002": 1}, ADDRESS)


def test_line_order_does_not_matter() -> None:
    assert cart_hash(*BASE) == cart_hash("R001", {"D0002": 1, "D0001": 2}, dict(ADDRESS))


def test_any_change_changes_the_hash() -> None:
    h = cart_hash(*BASE)
    assert cart_hash("R001", {"D0001": 3, "D0002": 1}, ADDRESS) != h
    assert cart_hash("R001", {"D0001": 2}, ADDRESS) != h
    assert cart_hash("R001", {"D0001": 2, "D0003": 1}, ADDRESS) != h
    assert cart_hash("R002", {"D0001": 2, "D0002": 1}, ADDRESS) != h
    assert cart_hash("R001", {"D0001": 2, "D0002": 1}, {**ADDRESS, "lng": 77.6}) != h
    assert cart_hash("R001", {"D0001": 2, "D0002": 1}, {**ADDRESS, "text": "1 New St"}) != h
    assert len(h) == 64
