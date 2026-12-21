import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

Status = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
CANCELLABLE: frozenset[Status] = frozenset({"PLACED", "ACCEPTED"})


@dataclass(frozen=True)
class OrderTimes:
    placed_at: datetime
    cancelled_at: datetime | None
    eta_minutes: int
    max_prep_minutes: int


def stage_offsets(order: OrderTimes) -> list[tuple[Status, int]]:
    return [
        ("PLACED", 0),
        ("ACCEPTED", 1),
        ("PREPARING", 2),
        ("OUT_FOR_DELIVERY", 2 + order.max_prep_minutes),
        ("DELIVERED", max(order.eta_minutes, 3 + order.max_prep_minutes)),
    ]


def _at(order: OrderTimes, sim_minutes: int, sim_speed: float) -> datetime:
    return order.placed_at + timedelta(seconds=sim_minutes * 60 / sim_speed)


def timeline(order: OrderTimes, now: datetime, sim_speed: float) -> list[tuple[Status, datetime]]:
    end = now if order.cancelled_at is None else min(now, order.cancelled_at)
    reached: list[tuple[Status, datetime]] = []
    for status, offset in stage_offsets(order):
        at = _at(order, offset, sim_speed)
        if offset == 0 or at <= end:
            reached.append((status, at))
    if order.cancelled_at is not None:
        reached.append(("CANCELLED", order.cancelled_at))
    return reached


def status_at(order: OrderTimes, now: datetime, sim_speed: float) -> Status:
    return timeline(order, now, sim_speed)[-1][0]


def can_cancel(order: OrderTimes, now: datetime, sim_speed: float) -> bool:
    return status_at(order, now, sim_speed) in CANCELLABLE


def minutes_remaining(order: OrderTimes, now: datetime, sim_speed: float) -> int:
    if order.cancelled_at is not None:
        return 0
    delivered = _at(order, stage_offsets(order)[-1][1], sim_speed)
    real_seconds = max((delivered - now).total_seconds(), 0)
    return math.ceil(round(real_seconds * sim_speed / 60, 6))
