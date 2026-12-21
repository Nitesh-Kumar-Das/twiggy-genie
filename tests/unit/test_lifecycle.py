from datetime import UTC, datetime, timedelta

import pytest

from app.core.lifecycle import OrderTimes, can_cancel, minutes_remaining, status_at, timeline

T0 = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
ORDER = OrderTimes(placed_at=T0, cancelled_at=None, eta_minutes=30, max_prep_minutes=20)
STAGES = [("ACCEPTED", 1), ("PREPARING", 2), ("OUT_FOR_DELIVERY", 22), ("DELIVERED", 30)]
BEFORE = {
    "ACCEPTED": "PLACED",
    "PREPARING": "ACCEPTED",
    "OUT_FOR_DELIVERY": "PREPARING",
    "DELIVERED": "OUT_FOR_DELIVERY",
}


@pytest.mark.parametrize("speed", [1, 10])
@pytest.mark.parametrize(("status", "sim_minutes"), STAGES)
def test_status_at_each_boundary(speed, status, sim_minutes) -> None:
    boundary = T0 + timedelta(seconds=sim_minutes * 60 / speed)
    one = timedelta(seconds=1)
    assert status_at(ORDER, boundary - one, speed) == BEFORE[status]
    assert status_at(ORDER, boundary, speed) == status
    assert status_at(ORDER, boundary + one, speed) == status


def test_delivered_waits_for_prep_when_eta_is_short() -> None:
    quick = OrderTimes(T0, None, eta_minutes=5, max_prep_minutes=20)
    assert status_at(quick, T0 + timedelta(minutes=22), 1) == "OUT_FOR_DELIVERY"
    assert status_at(quick, T0 + timedelta(minutes=23), 1) == "DELIVERED"


def test_placed_even_if_clock_reads_before_placed_at() -> None:
    assert status_at(ORDER, T0 - timedelta(seconds=5), 10) == "PLACED"


def test_cancelled_overrides_and_freezes_timeline() -> None:
    cancelled = OrderTimes(T0, T0 + timedelta(seconds=30), 30, 20)
    later = T0 + timedelta(hours=2)
    assert status_at(cancelled, later, 1) == "CANCELLED"
    assert [s for s, _ in timeline(cancelled, later, 1)] == ["PLACED", "CANCELLED"]
    assert minutes_remaining(cancelled, later, 1) == 0
    assert not can_cancel(cancelled, later, 1)


def test_can_cancel_only_placed_or_accepted() -> None:
    assert can_cancel(ORDER, T0, 1)
    assert can_cancel(ORDER, T0 + timedelta(minutes=1, seconds=30), 1)
    assert not can_cancel(ORDER, T0 + timedelta(minutes=2), 1)


def test_minutes_remaining_counts_sim_minutes() -> None:
    assert minutes_remaining(ORDER, T0, 10) == 30
    assert minutes_remaining(ORDER, T0 + timedelta(seconds=6), 10) == 29
    assert minutes_remaining(ORDER, T0 + timedelta(hours=1), 10) == 0


def test_timeline_lists_reached_stages_with_times() -> None:
    got = timeline(ORDER, T0 + timedelta(seconds=150), 10)
    assert got == [
        ("PLACED", T0),
        ("ACCEPTED", T0 + timedelta(seconds=6)),
        ("PREPARING", T0 + timedelta(seconds=12)),
        ("OUT_FOR_DELIVERY", T0 + timedelta(seconds=132)),
    ]
