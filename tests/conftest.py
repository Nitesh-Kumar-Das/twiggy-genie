import asyncio
import os
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from datetime import timedelta

import httpx
import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app import clock
from app.api.ratelimit import chat_limit, eval_limit, login_limit
from app.config import settings
from app.main import app, lifespan
from scripts.init_db import apply_schema
from scripts.seed import seed

TEST_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://twiggy:twiggy@localhost:5432/twiggy_test"
)
TRUNCATE_USER_TABLES = (
    "TRUNCATE users, api_tokens, carts, cart_items, confirmations, orders, conversations, "
    "messages CASCADE"
)


def pytest_asyncio_loop_factories(
    config: pytest.Config, item: pytest.Item
) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]]:
    return {"selector": asyncio.SelectorEventLoop}


def create_database_if_missing(url: str) -> None:
    name = conninfo_to_dict(url)["dbname"]
    admin_url = make_conninfo(url, dbname="postgres")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        found = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if found is None:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture(scope="session")
def database() -> str:
    if not str(conninfo_to_dict(TEST_URL)["dbname"]).endswith("_test"):
        pytest.exit(f"refusing to run: test database name must end in _test ({TEST_URL})")
    create_database_if_missing(TEST_URL)
    apply_schema(TEST_URL)
    seed(TEST_URL)
    settings.database_url = TEST_URL
    return TEST_URL


@pytest.fixture(autouse=True)
def clean_user_tables(request: pytest.FixtureRequest) -> Iterator[None]:
    if "database" in request.fixturenames:
        with psycopg.connect(TEST_URL) as conn:
            conn.execute(TRUNCATE_USER_TABLES)
    yield


@pytest.fixture(scope="session")
async def client(database: str) -> AsyncIterator[httpx.AsyncClient]:
    started, stop = asyncio.Event(), asyncio.Event()

    async def run_lifespan() -> None:
        async with lifespan(app):
            started.set()
            await stop.wait()

    task = asyncio.create_task(run_lifespan())
    waiter = asyncio.create_task(started.wait())
    await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
    if task.done():
        waiter.cancel()
        task.result()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c
    finally:
        stop.set()
        await task


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    eval_limit.hits.clear()
    login_limit.hits.clear()
    chat_limit.hits.clear()


@pytest.fixture
def advance_clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[timedelta], None]:
    real_now = clock.now

    def advance(by: timedelta) -> None:
        monkeypatch.setattr(clock, "now", lambda: real_now() + by)

    return advance
