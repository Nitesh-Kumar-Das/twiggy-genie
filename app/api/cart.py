from typing import Annotated

from fastapi import APIRouter, Path

from app.api.deps import CurrentUser
from app.models import AddItemIn, CartView, UpdateItemIn
from app.services import cart_service

router = APIRouter(prefix="/api/cart")


@router.get("")
async def view(user: CurrentUser) -> CartView:
    return await cart_service.view(user)


@router.post("/items")
async def add(data: AddItemIn, user: CurrentUser) -> CartView:
    return await cart_service.add(user, data.dish_id, data.quantity, data.replace_cart)


@router.patch("/items/{dish_id}")
async def update(
    dish_id: Annotated[str, Path(pattern=r"^D\d{4}$")], data: UpdateItemIn, user: CurrentUser
) -> CartView:
    return await cart_service.update(user, dish_id, data.quantity)


@router.delete("")
async def clear(user: CurrentUser) -> CartView:
    return await cart_service.clear(user)
