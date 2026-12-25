import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import HTTPException, Request

from .config import settings


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:  # longer than bcrypt's 72 bytes, or a corrupt hash
        return False


# Compared against when the account does not exist, so response time does not reveal it.
DUMMY_HASH = hash_password(uuid.uuid4().hex)


def create_token(user_id: uuid.UUID, tenant_id: uuid.UUID, version: int) -> str:
    expires = datetime.now(UTC) + timedelta(hours=settings.SESSION_HOURS)
    claims = {"sub": str(user_id), "tid": str(tenant_id), "sv": version, "exp": expires}
    return jwt.encode(claims, settings.SECRET_KEY, algorithm="HS256")


def read_token(token: str) -> tuple[uuid.UUID, uuid.UUID, int] | None:
    try:
        claims = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"], options={"require": ["exp", "sub"]})
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["tid"]), int(claims["sv"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


class RateLimiter:
    """Sliding window, per process. Put a shared store behind this before running several replicas."""

    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str, limit: int, window: int) -> None:
        current = time.monotonic()
        hits = self.hits[key]
        while hits and hits[0] <= current - window:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(429, "Too many attempts. Try again later.", {"Retry-After": str(window)})
        hits.append(current)

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self.hits.clear()
        else:
            self.hits.pop(key, None)


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    if settings.TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"
