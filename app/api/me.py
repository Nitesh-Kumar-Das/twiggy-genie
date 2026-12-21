from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.models import Profile, ProfileIn, UsualOrder
from app.services import order_service, profile_service

router = APIRouter(prefix="/api/me")


@router.get("")
async def get_me(user: CurrentUser) -> Profile:
    return user


@router.put("")
async def put_me(data: ProfileIn, user: CurrentUser) -> Profile:
    return await profile_service.update(user.id, data)


@router.get("/usual")
async def get_usual(user: CurrentUser) -> UsualOrder | None:
    return await order_service.usual(user)
