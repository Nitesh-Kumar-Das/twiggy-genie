from collections import defaultdict, deque
from datetime import datetime, timedelta

from fastapi import Request

from app import clock
from app.errors import DomainError

WINDOW = timedelta(minutes=1)


class RateLimit:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self.hits: defaultdict[str, deque[datetime]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        self.hit(request.client.host if request.client else "unknown")

    def hit(self, key: str) -> None:
        now = clock.now()
        hits = self.hits[key]
        while hits and hits[0] <= now - WINDOW:
            hits.popleft()
        if len(hits) >= self.per_minute:
            raise DomainError("RATE_LIMITED", f"Limit is {self.per_minute} requests a minute.")
        hits.append(now)


login_limit = RateLimit(10)
eval_limit = RateLimit(30)
chat_limit = RateLimit(20)
