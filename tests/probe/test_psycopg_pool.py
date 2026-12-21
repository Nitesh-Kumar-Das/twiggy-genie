import httpx
import pytest
from psycopg_pool import AsyncConnectionPool, PoolClosed

from app import db
from app.config import settings


async def test_lifespan_pool_returns_dict_rows(client: httpx.AsyncClient) -> None:
    async with db.connection() as conn:
        row = await (await conn.execute("SELECT 1 AS one")).fetchone()
    assert row == {"one": 1}


async def test_closed_pool_cannot_be_reopened() -> None:
    pool = AsyncConnectionPool(settings.database_url, open=False, min_size=1)
    await pool.open(wait=True)
    await pool.close()
    with pytest.raises(PoolClosed):
        await pool.open()
