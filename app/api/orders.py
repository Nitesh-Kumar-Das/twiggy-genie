import asyncio
from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.deps import CurrentUser, Token
from app.errors import DomainError
from app.models import CancelOut, OrderView, PlaceIn, PlaceOut, PreviewOut
from app.services import auth_service, order_service

router = APIRouter(prefix="/api/orders")

POLL_SECONDS = 3.0
FINAL_STATUSES = {"DELIVERED", "CANCELLED"}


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


async def owned_order(order_id: str, user: CurrentUser) -> OrderView:
    return await order_service.track(user, order_id)


@router.get("/{order_id}/events", response_class=EventSourceResponse)
async def events(
    order_id: str,
    token: Token,
    user: CurrentUser,
    first: Annotated[OrderView, Depends(owned_order)],
) -> AsyncIterable[ServerSentEvent]:
    view, last = first, None
    while True:
        if view.status != last:
            yield ServerSentEvent(event="status", data=view)
            last = view.status
        if view.status in FINAL_STATUSES:
            return
        await asyncio.sleep(POLL_SECONDS)
        try:
            user = await auth_service.authenticate(token)
            view = await order_service.track(user, order_id)
        except DomainError as err:
            yield ServerSentEvent(event="error", data={"code": err.code})
            return
