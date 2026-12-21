from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import DomainError
from app.models import Profile
from app.services import auth_service

_bearer = HTTPBearer(auto_error=False)


def bearer_token(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if creds is None:
        raise DomainError("UNAUTHORIZED", "The bearer token is missing, invalid or expired.")
    return creds.credentials


async def current_user(token: Annotated[str, Depends(bearer_token)]) -> Profile:
    return await auth_service.authenticate(token)


Token = Annotated[str, Depends(bearer_token)]
CurrentUser = Annotated[Profile, Depends(current_user)]
