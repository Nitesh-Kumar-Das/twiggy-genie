from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import CurrentUser
from app.models import MenuOut, SearchOut, SearchQuery
from app.services import catalog_service

router = APIRouter(prefix="/api/restaurants")


@router.get("")
async def search(q: Annotated[SearchQuery, Query()], user: CurrentUser) -> SearchOut:
    return await catalog_service.search(user, q)


@router.get("/{restaurant_id}/menu")
async def menu(
    restaurant_id: Annotated[str, Path(pattern=r"^R\d{3}$")], user: CurrentUser
) -> MenuOut:
    return await catalog_service.menu(user, restaurant_id)
