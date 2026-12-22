from datetime import UTC, datetime, timedelta

import pytest

from app.core.hours import IST, meal_slot, open_now, parse_hours


def ist(hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(2026, 12, 21, h, m, tzinfo=IST)


@pytest.mark.parametrize(
    ("at", "day", "night"),
    [
        ("01:00", False, True),
        ("09:59", False, False),
        ("10:00", True, False),
        ("17:59", True, False),
        ("18:00", True, True),
        ("23:00", False, True),
        ("02:00", False, False),
    ],
)
def test_open_now(at, day, night) -> None:
    assert open_now("10:00-23:00", ist(at)) is day
    assert open_now("18:00-02:00", ist(at)) is night


def test_utc_input_is_converted_to_ist() -> None:
    assert open_now("10:00-23:00", datetime(2026, 12, 21, 4, 30, tzinfo=UTC)) is True
    assert open_now("10:00-23:00", datetime(2026, 12, 21, 4, 29, tzinfo=UTC)) is False


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError):
        open_now("10:00-23:00", datetime(2026, 12, 21, 12, 0))


def test_parse_hours() -> None:
    start, end = parse_hours("18:00-02:00")
    assert (start.hour, end.hour) == (18, 2)
    assert IST.utcoffset(None) == timedelta(hours=5, minutes=30)


@pytest.mark.parametrize(
    ("hour", "minute", "slot"),
    [
        (0, 30, "late night"),
        (4, 59, "late night"),
        (5, 0, "breakfast"),
        (10, 59, "breakfast"),
        (11, 0, "lunch"),
        (16, 0, "snacks"),
        (19, 0, "dinner"),
        (22, 59, "dinner"),
        (23, 0, "late night"),
    ],
)
def test_B2_meal_slot_boundaries_in_ist(hour, minute, slot) -> None:
    at = datetime(2026, 12, 22, hour, minute, tzinfo=IST)
    assert meal_slot(at) == slot
    assert meal_slot(at.astimezone(UTC)) == slot
