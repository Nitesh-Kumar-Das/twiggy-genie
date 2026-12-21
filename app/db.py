from contextlib import AbstractAsyncContextManager

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

_pool: AsyncConnectionPool | None = None


async def open_pool(url: str) -> None:
    global _pool
    _pool = AsyncConnectionPool(
        url,
        open=False,
        min_size=1,
        max_size=10,
        timeout=5,
        kwargs={"row_factory": dict_row, "prepare_threshold": None},
        check=AsyncConnectionPool.check_connection,
    )
    await _pool.open(wait=True)


async def close_pool() -> None:
    if _pool is not None:
        await _pool.close()


def connection() -> AbstractAsyncContextManager[AsyncConnection]:
    if _pool is None:
        raise RuntimeError("database pool is not open; app.main's lifespan opens it")
    return _pool.connection()
