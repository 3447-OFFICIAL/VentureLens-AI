import asyncio
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select, text

from ..models import RateHit
from .config import settings
from .database import SessionLocal, engine


# bcrypt is deliberately slow, so it runs on a thread and other requests carry on.
async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hash, password)


async def verify_password(password: str, hashed: str) -> bool:
    return await asyncio.to_thread(_verify, password, hashed)


def _hash(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:  # longer than bcrypt's 72 bytes, or a corrupt hash
        return False


# Checked against when an address is unknown, so both cases take as long.
DUMMY_HASH = _hash(uuid.uuid4().hex)



def create_token(user_id: uuid.UUID, tenant_id: uuid.UUID, version: int, sso: bool = False) -> str:
    expires = datetime.now(UTC) + timedelta(hours=settings.SESSION_HOURS)
    claims = {"sub": str(user_id), "tid": str(tenant_id), "sv": version, "sso": sso, "exp": expires}
    return jwt.encode(claims, settings.SECRET_KEY, algorithm="HS256")


def read_token(token: str) -> tuple[uuid.UUID, uuid.UUID, int, bool] | None:
    try:
        claims = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"], options={"require": ["exp", "sub"]})
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["tid"]), int(claims["sv"]), bool(claims.get("sso"))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


class RateLimiter:
    """Sliding window kept in the database, so the limit holds across every API copy.

    It commits on its own connection: a request that fails still counts.
    """

    LONGEST_WINDOW = 3600

    async def check(self, key: str, limit: int, window: int) -> None:
        current = time.time()
        async with SessionLocal() as db:
            if engine.dialect.name == "postgresql":
                await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"), {"key": key})
            await db.execute(delete(RateHit).where(RateHit.key == key, RateHit.at <= current - window))
            hits = (await db.execute(select(func.count(RateHit.id)).where(RateHit.key == key))).scalar_one()
            if hits >= limit:
                await db.commit()
                raise HTTPException(429, "Too many attempts. Try again later.", {"Retry-After": str(window)})
            db.add(RateHit(key=key, at=current))
            # Now and then, drop rows of keys that never came back.
            if secrets.randbelow(200) == 0:
                await db.execute(delete(RateHit).where(RateHit.at <= current - self.LONGEST_WINDOW))
            await db.commit()

    async def reset(self, key: str) -> None:
        async with SessionLocal() as db:
            await db.execute(delete(RateHit).where(RateHit.key == key))
            await db.commit()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    if settings.TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"
