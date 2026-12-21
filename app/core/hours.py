from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def parse_hours(hours: str) -> tuple[time, time]:
    start, end = hours.split("-")
    return time.fromisoformat(start), time.fromisoformat(end)


def open_now(hours: str, now: datetime) -> bool:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    start, end = parse_hours(hours)
    t = now.astimezone(IST).time()
    if start <= end:
        return start <= t < end
    return t >= start or t < end
