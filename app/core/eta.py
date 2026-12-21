import math
from collections.abc import Iterable

EARTH_RADIUS_KM = 6371
ROAD_FACTOR = 1.3
SPEED_KMPH = 20

CITY_POINTS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.96801, 77.58710),
    "Mumbai": (19.05897, 72.87822),
    "Delhi": (28.62248, 77.21457),
    "Hyderabad": (17.38923, 78.48036),
    "Chennai": (13.06893, 80.27467),
    "Pune": (18.51159, 73.87447),
}


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def travel_minutes(a: tuple[float, float], b: tuple[float, float]) -> int:
    return math.ceil(round(haversine_km(a, b) * ROAD_FACTOR / SPEED_KMPH * 60, 6))


def cart_eta(prep_minutes: Iterable[int], travel: int) -> int:
    return max(prep_minutes) + travel
