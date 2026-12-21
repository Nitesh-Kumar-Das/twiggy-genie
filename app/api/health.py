import psycopg
from fastapi import APIRouter

from app import db
from app.config import settings

router = APIRouter()


@router.get("/healthz")
async def healthz() -> dict[str, bool | str]:
    try:
        async with db.connection() as conn:
            await conn.execute("SELECT 1")
        db_ok = True
    except psycopg.Error:
        db_ok = False
    return {"ok": True, "db": db_ok, "version": settings.version}
