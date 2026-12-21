from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.models import CancelOut, OrderView, PlaceIn, PlaceOut, PreviewOut
from app.services import order_service

router = APIRouter(prefix="/api/orders")


@router.post("/preview")
async def preview(user: CurrentUser) -> PreviewOut:
    return await order_service.preview(user)


@router.post("", status_code=201)
async def place(data: PlaceIn, user: CurrentUser) -> PlaceOut:
    return await order_service.place(user, data.confirmation_id, data.acknowledge_total)


@router.get("")
async def recent(user: CurrentUser) -> list[OrderView]:
    return await order_service.recent(user)


@router.get("/{order_id}")
async def track(order_id: str, user: CurrentUser) -> OrderView:
    return await order_service.track(user, order_id)


@router.post("/{order_id}/cancel")
async def cancel(order_id: str, user: CurrentUser) -> CancelOut:
    return await order_service.cancel(user, order_id)
