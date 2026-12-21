from fastapi import APIRouter, Depends, Response

from app.api.deps import CurrentUser, Token
from app.api.ratelimit import login_limit
from app.models import AuthOut, LoginIn, SignupIn
from app.services import auth_service

router = APIRouter(prefix="/api/auth")


@router.post("/signup", status_code=201)
async def signup(data: SignupIn) -> AuthOut:
    return await auth_service.signup(data)


@router.post("/login", dependencies=[Depends(login_limit)])
async def login(data: LoginIn) -> AuthOut:
    return await auth_service.login(data.email, data.password)


@router.post("/logout", status_code=204)
async def logout(token: Token, user: CurrentUser) -> Response:
    await auth_service.logout(token)
    return Response(status_code=204)
