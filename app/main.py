from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import db
from app.api import health
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await db.open_pool(settings.database_url)
    try:
        yield
    finally:
        await db.close_pool()


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.include_router(health.router)
