import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import db
from app.api import auth, cart, catalog, chat, health, me, orders, web
from app.api import eval as eval_api
from app.config import settings
from app.errors import DomainError
from app.mcp import server as mcp_server

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not (settings.llm_api_key and settings.llm_model):
        log.error("LLM_API_KEY or LLM_MODEL is not set: every Genie chat turn will fail")
    await db.open_pool(settings.database_url)
    try:
        async with mcp_server.mcp.session_manager.run():
            yield
    finally:
        await db.close_pool()


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(me.router)
app.include_router(catalog.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(eval_api.router)
app.include_router(chat.router)
app.include_router(web.router)
app.mount("/assets", web.assets, name="assets")
app.mount("/", mcp_server.http_app)


@app.exception_handler(DomainError)
async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
    return JSONResponse(exc.body(), status_code=exc.status, headers=headers)
