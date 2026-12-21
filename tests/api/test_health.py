from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from psycopg_pool import PoolTimeout

from app import db


async def test_healthz_reports_db_up(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True and body["db"] is True
    assert set(body) == {"ok", "db", "version"}


async def test_healthz_reports_db_down_when_the_pool_times_out(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    @asynccontextmanager
    async def timed_out() -> AsyncIterator[None]:
        raise PoolTimeout("couldn't get a connection after 5.00 sec")
        yield

    monkeypatch.setattr(db, "connection", timed_out)
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["db"] is False
