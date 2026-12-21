from app.core.cart_hash import cart_hash

BASE = ("R001", {"D0001": 2, "D0002": 1}, (12.9, 77.5))


def test_line_order_does_not_matter() -> None:
    assert cart_hash(*BASE) == cart_hash("R001", {"D0002": 1, "D0001": 2}, (12.9, 77.5))


def test_any_change_changes_the_hash() -> None:
    h = cart_hash(*BASE)
    assert cart_hash("R001", {"D0001": 3, "D0002": 1}, (12.9, 77.5)) != h
    assert cart_hash("R001", {"D0001": 2}, (12.9, 77.5)) != h
    assert cart_hash("R001", {"D0001": 2, "D0003": 1}, (12.9, 77.5)) != h
    assert cart_hash("R002", {"D0001": 2, "D0002": 1}, (12.9, 77.5)) != h
    assert cart_hash("R001", {"D0001": 2, "D0002": 1}, (12.9, 77.6)) != h
    assert len(h) == 64
