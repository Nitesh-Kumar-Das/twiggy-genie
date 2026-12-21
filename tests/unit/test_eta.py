import math

import pytest

from app.core.eta import CITY_POINTS, cart_eta, haversine_km, travel_minutes


def test_one_degree_of_latitude() -> None:
    assert haversine_km((0, 0), (1, 0)) == pytest.approx(6371 * math.pi / 180, abs=0.5)


def test_quarter_of_the_equator() -> None:
    assert haversine_km((0, 0), (0, 90)) == pytest.approx(6371 * math.pi / 2, abs=0.5)


def test_same_point_is_zero_travel() -> None:
    p = CITY_POINTS["Pune"]
    assert travel_minutes(p, p) == 0


def test_travel_rounds_up() -> None:
    one_km = 1 / (6371 * math.pi / 180)
    assert travel_minutes((0, 0), (one_km, 0)) == math.ceil(1.3 / 20 * 60)


def test_exact_minute_does_not_round_up() -> None:
    km_for_39_min = 39 * 20 / 60 / 1.3
    lat = km_for_39_min / (6371 * math.pi / 180)
    assert travel_minutes((0, 0), (lat, 0)) == 39


def test_cart_eta_uses_max_prep() -> None:
    assert cart_eta([10, 25, 15], 7) == 32
