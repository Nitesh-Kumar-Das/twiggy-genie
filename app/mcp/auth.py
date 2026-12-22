from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken

from app.errors import DomainError
from app.models import Profile
from app.services import auth_service


class DbTokenVerifier:
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            user = await auth_service.authenticate(token)
        except DomainError:
            return None
        return AccessToken(token=token, client_id=str(user.id), scopes=[])


async def current_user() -> Profile:
    access = get_access_token()
    if access is None:
        raise DomainError("UNAUTHORIZED", "The bearer token is missing, invalid or expired.")
    return await auth_service.authenticate(access.token)
