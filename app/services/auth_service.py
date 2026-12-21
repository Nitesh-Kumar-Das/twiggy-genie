import asyncio
import hashlib
import secrets
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from psycopg import AsyncConnection

from app import clock, db
from app.core.eta import CITY_POINTS
from app.errors import DomainError
from app.models import AuthOut, EvalTokenIn, Profile, SignupIn
from app.repo import tokens, users
from app.services.profile_service import checked_allergens, checked_city, profile_fields

TOKEN_TTL = timedelta(days=7)
EVAL_TOKEN_TTL = timedelta(hours=24)

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _issue_token(conn: AsyncConnection, user_id: UUID, ttl: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    now = clock.now()
    await tokens.insert_token(conn, hash_token(token), user_id, now, now + ttl)
    return token


async def _create_user(fields: dict[str, Any], ttl: timedelta) -> tuple[str, Profile]:
    try:
        async with db.connection() as conn:
            row = await users.insert_user(conn, {**fields, "created_at": clock.now()})
            token = await _issue_token(conn, row["id"], ttl)
    except psycopg.errors.UniqueViolation:
        raise DomainError("EMAIL_TAKEN", "An account with this email already exists.") from None
    return token, Profile(**row)


async def signup(data: SignupIn) -> AuthOut:
    fields = profile_fields(data)
    pw_hash = await asyncio.to_thread(_hasher.hash, data.password)
    fields |= {"email": data.email.strip(), "pw_hash": pw_hash, "is_eval": False}
    token, user = await _create_user(fields, TOKEN_TTL)
    return AuthOut(token=token, user=user)


def _password_ok(pw_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(pw_hash or _DUMMY_HASH, password) and pw_hash is not None
    except (VerificationError, InvalidHashError):
        return False


async def login(email: str, password: str) -> AuthOut:
    async with db.connection() as conn:
        row = await users.get_login(conn, email.strip())
        pw_hash = row.pop("pw_hash") if row else None
        if not await asyncio.to_thread(_password_ok, pw_hash, password):
            raise DomainError("INVALID_CREDENTIALS", "Email or password is wrong.")
        token = await _issue_token(conn, row["id"], TOKEN_TTL)
    return AuthOut(token=token, user=Profile(**row))


async def logout(token: str) -> None:
    async with db.connection() as conn:
        await tokens.revoke(conn, hash_token(token), clock.now())


async def authenticate(token: str) -> Profile:
    async with db.connection() as conn:
        row = await tokens.user_for_token(conn, hash_token(token), clock.now())
    if row is None:
        raise DomainError("UNAUTHORIZED", "The bearer token is missing, invalid or expired.")
    return Profile(**row)


async def create_eval_user(data: EvalTokenIn) -> str:
    city = checked_city(data.city)
    lat, lng = CITY_POINTS[city]
    fields = {
        "email": f"eval-{uuid4().hex}@eval.twiggy.invalid",
        "pw_hash": None,
        "name": "Eval User",
        "city": city,
        "address_text": f"{city} city centre",
        "lat": lat,
        "lng": lng,
        "diet": data.diet,
        "allergens": checked_allergens(data.allergens or []),
        "default_budget": data.budget or 500,
        "is_eval": True,
    }
    token, _ = await _create_user(fields, EVAL_TOKEN_TTL)
    return token
