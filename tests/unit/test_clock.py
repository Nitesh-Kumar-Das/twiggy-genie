from datetime import UTC

from app import clock


def test_now_is_timezone_aware_utc() -> None:
    assert clock.now().tzinfo is UTC
